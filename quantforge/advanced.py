"""Trailing indicators aligned to input rows. No third-party dependencies."""
from math import isfinite
from statistics import fmean, pstdev

from .indicators import _wilder, atr, ema, rsi


def _period(n):
    if type(n) is not int or n < 1:
        raise ValueError("Expected a positive integer window")
    return n


def _positive(x):
    if not isfinite(x) or x <= 0:
        raise ValueError("Expected a positive finite parameter")


def supertrend(bars, period=10, multiplier=3.0):
    """Return (trailing band, direction). +1 indicates an uptrend."""
    _positive(multiplier)
    line = [None] * len(bars)
    direction = line.copy()
    for i, width in enumerate(atr(bars, period)):
        if width is None:
            continue
        bar = bars[i]
        mid = (bar.high + bar.low) / 2
        upper, lower = mid + multiplier * width, mid - multiplier * width
        if i == period - 1:
            state = -1
        else:
            prev = bars[i - 1].close
            if prev <= ceiling:
                upper = min(upper, ceiling)
            if prev >= floor:
                lower = max(lower, floor)
            if state < 0 and bar.close > upper:
                state = 1
            elif state > 0 and bar.close < lower:
                state = -1
        ceiling, floor = upper, lower
        line[i] = lower if state > 0 else upper
        direction[i] = state
    return line, direction


def adx(bars, period=14):
    """Wilder ADX. The common smoothed true range cancels in DX."""
    _period(period)
    positive, negative = [], []
    for prev, bar in zip(bars, bars[1:]):
        up, down = bar.high - prev.high, prev.low - bar.low
        positive.append(up if up > max(down, 0) else 0)
        negative.append(down if down > max(up, 0) else 0)
    dx = []
    for p, m in zip(_wilder(positive, period), _wilder(negative, period)):
        if p is not None:
            dx.append(100 * abs(p - m) / (p + m) if p + m else 0)
    return [None] * min(period, len(bars)) + _wilder(dx, period)


def macd(values, fast=12, slow=26, signal=9):
    """Return (MACD line, signal EMA, histogram), seeded from row zero."""
    if _period(fast) >= _period(slow):
        raise ValueError("Fast window must be shorter than slow window")
    line = [a - b for a, b in zip(ema(values, fast), ema(values, slow))]
    smooth = ema(line, signal)
    return line, smooth, [a - b for a, b in zip(line, smooth)]


def vwap(bars, volumes, sessions=None):
    """Cumulative typical-price VWAP, resetting on changes of session key."""
    if len(volumes) != len(bars) or (sessions is not None and len(sessions) != len(bars)):
        raise ValueError("Volumes and optional session keys must align with bars")
    result = []
    total = weight = 0.0
    for i, (bar, volume) in enumerate(zip(bars, volumes)):
        if not isfinite(volume) or volume < 0:
            raise ValueError("Volume must be finite and nonnegative")
        if sessions is not None and i and sessions[i] != sessions[i - 1]:
            total = weight = 0.0
        total += (bar.high + bar.low + bar.close) / 3 * volume
        weight += volume
        result.append(total / weight if weight else None)
    return result


def _windows(data, n):
    _period(n)
    for end in range(n, len(data) + 1):
        yield end - 1, data[end - n:end]


def bollinger_bands(values, period=20, deviations=2.0):
    """Return (upper, mean, lower) using population standard deviation."""
    _positive(deviations)
    upper, middle, lower = ([None] * len(values) for _ in range(3))
    for i, window in _windows(values, period):
        center, width = fmean(window), deviations * pstdev(window)
        upper[i], middle[i], lower[i] = center + width, center, center - width
    return upper, middle, lower


def stochastic_rsi(values, period=14, window=14):
    """Raw StochRSI in [0, 100]. A flat RSI window returns neutral 50."""
    result = [None] * len(values)
    for i, group in _windows(rsi(values, period), window):
        if group[0] is not None:
            low, high = min(group), max(group)
            result[i] = 100 * (group[-1] - low) / (high - low) if high > low else 50
    return result


def donchian_channel(bars, period=20):
    """Return (highest high, midpoint, lowest low) including current bar."""
    upper, middle, lower = ([None] * len(bars) for _ in range(3))
    for i, group in _windows(bars, period):
        upper[i] = max(b.high for b in group)
        lower[i] = min(b.low for b in group)
        middle[i] = (upper[i] + lower[i]) / 2
    return upper, middle, lower


def parabolic_sar(bars, step=0.02, maximum=0.2):
    """Close-based initial direction, two-bar clamp and touch reversal."""
    _positive(step)
    _positive(maximum)
    if step > maximum:
        raise ValueError("Step cannot exceed maximum")
    if len(bars) < 2:
        return [None] * len(bars)
    rising = bars[1].close >= bars[0].close
    low = min(b.low for b in bars[:2])
    high = max(b.high for b in bars[:2])
    sar, extreme = (low, high) if rising else (high, low)
    acceleration = step
    result = [None, sar]
    for i in range(2, len(bars)):
        bar = bars[i]
        candidate = sar + acceleration * (extreme - sar)
        if rising:
            sar = min(candidate, bars[i - 1].low, bars[i - 2].low)
            reverse = bar.low <= sar
            new_extreme = max(extreme, bar.high)
        else:
            sar = max(candidate, bars[i - 1].high, bars[i - 2].high)
            reverse = bar.high >= sar
            new_extreme = min(extreme, bar.low)
        if reverse:
            rising = not rising
            sar, acceleration = new_extreme, step
            extreme = bar.high if rising else bar.low
        elif new_extreme != extreme:
            acceleration = min(maximum, acceleration + step)
            extreme = new_extreme
        result.append(sar)
    return result
