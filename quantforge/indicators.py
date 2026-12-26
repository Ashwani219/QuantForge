"""Causal indicators. EMA uses a first-observation seed."""


def ema(values, period):
    if type(period) is not int or period < 1:
        raise ValueError("Expected a positive integer period")
    result = []
    for value in values:
        previous = result[-1] if result else value
        result.append(previous + 2 * (value - previous) / (period + 1))
    return result


def _wilder(values, period):
    if type(period) is not int or period < 1:
        raise ValueError("Expected a positive integer period")
    out = [None] * len(values)
    if len(values) >= period:
        out[period - 1] = sum(values[:period]) / period
        for i in range(period, len(values)):
            out[i] = (out[i-1] * (period - 1) + values[i]) / period
    return out


def rsi(values, period=14):
    changes = [b - a for a, b in zip(values, values[1:])]
    up = _wilder([max(0, d) for d in changes], period)
    down = _wilder([max(0, -d) for d in changes], period)
    return [None] * min(1, len(values)) + [
        None if u is None else 100 * u / (u + d) if u + d else 50
        for u, d in zip(up, down)
    ]


def atr(bars, period=14):
    ranges = []
    for i, bar in enumerate(bars):
        prev = bars[i-1].close if i else bar.open
        ranges.append(max(bar.high, prev) - min(bar.low, prev))
    return _wilder(ranges, period)


def _trend_details(bars, fast, slow, factor, interval=None):
    from .engine import _resample_with_indices

    if not 0 < fast < slow:
        raise ValueError("Require 0 < fast < slow")
    groups, completed, gaps = _resample_with_indices(bars, factor, interval)
    prices = [bar.close for bar in groups]
    a, b = ema(prices, fast), ema(prices, slow)
    signals = [0] * len(bars)
    for n, end in enumerate(completed):
        if n + 1 < slow:
            continue
        state = int(a[n] > b[n]) - int(a[n] < b[n])
        next_end = completed[n+1] if n+1 < len(completed) else len(bars)
        signals[end:next_end] = [state] * (next_end - end)

    warnings = []
    if gaps:
        warnings.append(
            f"Detected {gaps} candle gap(s). Groups restarted after each gap; "
            "incomplete groups were skipped."
        )
    if len(groups) < slow:
        warnings.append(
            f"Not enough data for EMA warm-up: {len(groups)} of {slow} "
            "completed signal candles. Add more data or lower the timeframe factor "
            "or slow EMA period."
        )
    elif completed[slow-1] == len(bars)-1:
        warnings.append("EMA warm-up finished on the last candle. No next candle to fill an order.")
    return signals, warnings


def trend(bars, fast=9, slow=21, factor=1):
    """EMA state from completed groups; keep the prior state until the next close."""
    return _trend_details(bars, fast, slow, factor)[0]
