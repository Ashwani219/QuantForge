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


def trend(bars, fast=9, slow=21, factor=1):
    """EMA state from completed higher-timeframe groups."""
    from .engine import resample
    if not 0 < fast < slow:
        raise ValueError("Require 0 < fast < slow")
    prices = [b.close for b in resample(bars, factor)]
    a, b = ema(prices, fast), ema(prices, slow)
    result = []
    for i in range(1, len(bars) + 1):
        n = i // factor
        result.append(0 if n < slow else int(a[n-1] > b[n-1]) - int(a[n-1] < b[n-1]))
    return result
