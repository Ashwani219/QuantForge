"""One fixed-size position, next-open execution, close-marked equity."""
import csv
from dataclasses import dataclass
from datetime import datetime
from math import isfinite, floor, ceil


@dataclass(frozen=True)
class Bar:
    time: datetime
    open: float
    high: float
    low: float
    close: float

    def __post_init__(self):
        if not all(map(isfinite, (self.open, self.high, self.low, self.close))):
            raise ValueError("Non-finite price")
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("Invalid candle range")


def _parse_time(value):
    # Python 3.10 accepts +00:00 but not the equivalent trailing UTC Z.
    if isinstance(value, str) and value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def load(path):
    with open(path, encoding="utf-8-sig", newline="") as source:
        bars = [Bar(_parse_time(row["time"]),
                    *(float(row[k]) for k in ("open", "high", "low", "close")))
                for row in csv.DictReader(source)]
    if not bars or any(a.time >= b.time for a, b in zip(bars, bars[1:])):
        raise ValueError("Expected nonempty, strictly increasing timestamps")
    return bars


def _resample_with_indices(bars, factor, interval=None):
    """Return completed groups, their source row indices, and the gap count."""
    if type(factor) is not int or factor < 1:
        raise ValueError("Invalid timeframe factor")
    if factor == 1:
        return list(bars), list(range(len(bars))), 0
    if len(bars) < 2:
        return [], [], 0

    step = interval or (bars[1].time - bars[0].time)
    if step.total_seconds() <= 0:
        raise ValueError("Expected strictly increasing timestamps")
    result, completed = [], []
    start = gaps = 0
    for i, bar in enumerate(bars):
        if i:
            delta = bar.time - bars[i-1].time
            if delta < step:
                raise ValueError(
                    "Cannot infer the candle interval: a later timestamp spacing is "
                    "shorter than the first. Start the CSV with two consecutive "
                    "candles at the intended source timeframe."
                )
            if delta > step or (interval is not None and bar.time.date() != bars[i-1].time.date()):
                start = i
                gaps += 1
        if i - start + 1 == factor:
            group = bars[start:i+1]
            result.append(Bar(bar.time, group[0].open, max(b.high for b in group),
                              min(b.low for b in group), bar.close))
            completed.append(i)
            start = i + 1
    return result, completed, gaps


def resample(bars, factor):
    """Group consecutive rows, restarting at each gap; drop incomplete groups."""
    return _resample_with_indices(bars, factor)[0]


def contracts(budget, stop, multiplier=1, fee=0, slip=0):
    """Planned risk only. Gaps can exceed this budget."""
    if not all(map(isfinite, (budget, stop, multiplier, fee, slip))) or min(
            budget, fee, slip) < 0 or min(stop, multiplier) <= 0:
        raise ValueError("Invalid sizing inputs")
    return floor(budget / ((stop + 2 * slip) * multiplier + 2 * fee))


def spread(legs):
    """Combine synchronized (signed ratio, premium bars) into a synthetic spread."""
    legs = list(legs)
    if not legs or any(not bars or not ratio for ratio, bars in legs):
        raise ValueError("Empty spread or zero ratio")
    times = [b.time for b in legs[0][1]]
    if any([b.time for b in bars] != times for _, bars in legs):
        raise ValueError("Leg timestamps differ")
    result = []
    for i, t in enumerate(times):
        op = sum(q * bars[i].open for q, bars in legs)
        cl = sum(q * bars[i].close for q, bars in legs)
        result.append(Bar(t, op, max(op, cl), min(op, cl), cl))
    return result


def audit(bars, strategy):
    """Return the first prefix length where future rows change a signal."""
    full = list(strategy(bars))
    if len(full) != len(bars):
        raise ValueError("One signal required per row")
    for n in range(1, len(bars)):
        if list(strategy(bars[:n])) != full[:n]:
            return n
    return None


def backtest(bars, signals, capital=100000, lots=1, multiplier=1, fee=0,
             slip=0, stop=None, target=None, *, reenter=True, trail=None, breakeven=None,
             entry_allowed=None, forced_exits=None, contract_terms=None):
    """Signals are desired states -1, 0, 1. Fee per contract per side.

    With reenter=False, a protective exit blocks that desired state until
    the signal goes flat or changes direction.
    """
    if not bars or len(signals) != len(bars) or any(s not in (-1, 0, 1) for s in signals):
        raise ValueError("Provide one -1/0/1 signal per bar")
    if any(a.time >= b.time for a, b in zip(bars, bars[1:])):
        raise ValueError("Bars must be sorted and unique")
    if type(lots) is not int or lots < 1 or min(fee, slip) < 0 or any(
            not isfinite(x) for x in (capital, multiplier, fee, slip)) or any(
            x is not None and (not isfinite(x) or x <= 0)
            for x in (capital, multiplier, stop, target, trail, breakeven)):
        raise ValueError("Invalid execution parameters")
    cash = peak = capital
    drawdown = side = entry = 0
    trades, curve = [], []
    blocked = 0
    units = lots * multiplier
    tick = None
    forced_exits = forced_exits or {}

    def execute(price, direction):
        fill = price + direction * slip
        if tick is None:
            return fill
        quotient = round(fill / tick, 10)
        return (ceil(quotient) if direction > 0 else floor(quotient)) * tick

    def close(price, reason):
        nonlocal cash, side, blocked
        fill = execute(price, -side)
        pnl = (fill - entry) * side * units - 2 * fee * lots
        cash += pnl + fee * lots
        trades.append(dict(start=start, end=i, side=side, entry=entry,
                           exit=fill, pnl=pnl, reason=reason))
        if not reenter and reason in {"gap stop", "gap target", "stop", "target"}:
            blocked = side
        side = 0

    for i, bar in enumerate(bars):
        wanted = signals[i-1] if i else 0
        if wanted != blocked:
            blocked = 0
        if side and wanted != side:
            close(bar.open, "signal")
        if (not side and wanted and wanted != blocked
                and (entry_allowed is None or entry_allowed[i])):
            side, start = wanted, i
            if contract_terms is not None:
                multiplier, tick = contract_terms[i]
                units = lots * multiplier
            entry = execute(bar.open, side)
            cash -= fee * lots
            protective = -stop if stop else float("-inf")
            if trail:
                protective = max(protective, -trail)
        if side:
            gap = side * (bar.open - entry)
            worst, best = sorted(side * (x - entry) for x in (bar.low, bar.high))
            if gap <= protective:
                close(bar.open, "gap stop")
            elif target and gap >= target:
                close(bar.open, "gap target")
            elif worst <= protective:
                close(entry + side * protective, "stop")
            elif target and best >= target:
                close(entry + side * target, "target")
            elif i in forced_exits:
                close(bar.close, forced_exits[i])
            elif i == len(bars)-1:
                close(bar.close, "end")
            # Only completed bars can tighten the following bar's stop.
            if trail:
                protective = max(protective, best - trail)
            if breakeven and best >= breakeven:
                protective = max(protective, 0)
        equity = cash + (bar.close - entry) * side * units
        peak = max(peak, equity)
        drawdown = max(drawdown, 100 * (peak - equity) / peak)
        curve.append(equity)
    return dict(equity=curve, trades=trades, net=cash-capital, drawdown=drawdown)
