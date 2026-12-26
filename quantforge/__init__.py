"""Quantora — offline research on fixed-interval candles."""
from .engine import Bar, audit, backtest, contracts, load, resample, spread
from .indicators import atr, ema, rsi, trend

__version__ = "0.3.1"

from .advanced import (
    adx, bollinger_bands, donchian_channel, macd,
    parabolic_sar, stochastic_rsi, supertrend, vwap,
)

from .options import OptionLeg, OptionsStrategy, PayoffSummary

from .strategies import ema_crossover_adx
