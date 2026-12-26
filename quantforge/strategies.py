"""Preset EMA crossovers with causal ADX confirmation."""
from math import isfinite

from .advanced import adx
from .engine import _resample_with_indices
from .indicators import ema


def ema_crossover_adx(bars, fast=9, slow=21, factor=1, adx_period=14, adx_min=22):
    """Return desired positions from completed signal candles, without lookahead."""
    return _crossover_details(bars, fast, slow, factor, adx_period, adx_min)[0]


def _crossover_details(bars, fast, slow, factor, adx_period, adx_min, interval=None):
    if type(fast) is not int or type(slow) is not int or not 0 < fast < slow:
        raise ValueError("Require integer EMA periods with 0 < fast < slow")
    if type(adx_period) is not int or adx_period < 2:
        raise ValueError("ADX period must be an integer of at least 2")
    if type(adx_min) not in (int, float) or not 0 <= adx_min <= 100 or not isfinite(adx_min):
        raise ValueError("ADX threshold must be between 0 and 100")
    groups, completed, gaps = _resample_with_indices(bars, factor, interval)
    closes = [bar.close for bar in groups]
    fast_values, slow_values = ema(closes, fast), ema(closes, slow)
    spread = [a - b for a, b in zip(fast_values, slow_values)]
    strength = adx(groups, adx_period)

    # The prior EMA must have finished its warm-up, and ADX must exist on
    # the signal candle. No delayed entry if ADX rises after the crossover.
    required = max(slow + 1, 2 * adx_period)
    signals, position = [0] * len(bars), 0
    for n in range(required - 1, len(groups)):
        cross = int(spread[n-1] <= 0 < spread[n]) - int(spread[n-1] >= 0 > spread[n])
        if cross:
            if strength[n] is not None and strength[n] > adx_min:
                position = cross
            elif position == -cross:
                position = 0
        end = completed[n]
        stop = completed[n+1] if n+1 < len(completed) else len(bars)
        signals[end:stop] = [position] * (stop - end)

    warnings = []
    if gaps:
        warnings.append(
            f"Detected {gaps} candle gap(s). Groups restarted after each gap; "
            "incomplete groups were skipped."
        )
    if len(groups) < required:
        warnings.append(
            f"Not enough data for EMA + ADX warm-up: {len(groups)} of {required} "
            "completed signal candles."
        )
    elif completed[required-1] == len(bars)-1:
        warnings.append("EMA + ADX warm-up finished on the last candle. No next candle to fill an order.")
    elif not any(signals[:-1]):
        warnings.append("No confirmed crossover had a next execution candle.")
    return signals, warnings
