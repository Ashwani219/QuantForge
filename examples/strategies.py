"""Run from the project root with python -m examples.strategies."""
from pathlib import Path

from quantforge import (
    adx, audit, backtest, bollinger_bands, donchian_channel, load, macd,
    parabolic_sar, stochastic_rsi, supertrend, vwap,
)


def trend_filter(bars):
    """Follow SuperTrend only when ADX reaches 25."""
    _, sides = supertrend(bars)
    return [s if a is not None and a >= 25 and s is not None else 0
            for s, a in zip(sides, adx(bars))]


def breakout(bars):
    """Hold a breakout until SAR invalidates it. Use the previous bar's channel."""
    high, _, low = donchian_channel(bars)
    state, signals = 0, []
    for i, sar in enumerate(parabolic_sar(bars)):
        price = bars[i].close
        if i and high[i - 1] is not None:
            if price > high[i - 1] and price > sar:
                state = 1
            elif price < low[i - 1] and price < sar:
                state = -1
            elif state * (price - sar) <= 0:
                state = 0
        signals.append(state)
    return signals


def reversion(bars):
    """Enter at a band extreme with StochRSI confirmation, exit at the mean."""
    prices = [b.close for b in bars]
    upper, mean, lower = bollinger_bands(prices)
    state, signals = 0, []
    for i, osc in enumerate(stochastic_rsi(prices)):
        if osc is not None and mean[i] is not None:
            if prices[i] < lower[i] and osc <= 20:
                state = 1
            elif prices[i] > upper[i] and osc >= 80:
                state = -1
            elif state * (prices[i] - mean[i]) >= 0:
                state = 0
        signals.append(state)
    return signals


def momentum(bars, volumes):
    """Combine MACD histogram sign with daily VWAP."""
    _, _, hist = macd([b.close for b in bars])
    anchor = vwap(bars, volumes, [b.time.date() for b in bars])
    return [0 if i < 25 or v is None else
            1 if b.close > v and h > 0 else -1 if b.close < v and h < 0 else 0
            for i, (b, v, h) in enumerate(zip(bars, anchor, hist))]


if __name__ == "__main__":
    bars = load(Path(__file__).with_name("synthetic.csv"))
    # Invented weights for the demo only. Supply aligned volumes for actual CSVs.
    weights = [100 + i % 17 for i in range(len(bars))]

    def volume_demo(rows):
        return momentum(rows, weights[:len(rows)])

    for strategy in (trend_filter, breakout, reversion, volume_demo):
        signals = strategy(bars)
        mismatch = audit(bars[:60], strategy)
        if mismatch is not None:
            raise RuntimeError(f"Unstable signal at prefix {mismatch}")
        result = backtest(bars, signals, fee=0.5, slip=0.1)
        print(f"{strategy.__name__:14} {len(result['trades']):3} trades  "
              f"net {result['net']:9.2f}  drawdown {result['drawdown']:.3f}%")
