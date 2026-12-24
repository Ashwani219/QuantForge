import unittest
from datetime import datetime, timedelta
from math import sqrt

import quantforge as q
from examples.strategies import breakout, momentum, reversion, trend_filter


def candles(prices):
    return [q.Bar(datetime(2026, 1, 1) + timedelta(minutes=i), p, p+1, p-1, p)
            for i, p in enumerate(prices)]


class AdvancedTests(unittest.TestCase):
    def test_supertrend_both_reversals(self):
        line, side = q.supertrend(candles([10, 10, 14, 15, 8]), 2, 1)
        self.assertEqual(side, [None, -1, 1, 1, -1])
        self.assertEqual(line, [None, 12, 10.5, 12.25, 13.375])

    def test_adx_mixed_direction(self):
        # First DX is 100/3. Second DX is 60 after Wilder smoothing.
        result = q.adx(candles([10, 12, 11, 12]), 2)
        self.assertEqual(result[:3], [None] * 3)
        self.assertAlmostEqual(result[3], (100/3 + 60)/2)
        self.assertEqual(q.adx(candles([4]*4), 2)[-1], 0)

    def test_macd(self):
        line, signal, hist = q.macd([1, 4, 4], 1, 3, 3)
        self.assertEqual(line, [0, 1.5, .75])
        self.assertEqual(signal, [0, .75, .75])
        self.assertEqual(hist, [0, .75, 0])

    def test_vwap_reset_and_zero_volume(self):
        bars = candles([10, 20, 30, 40, 50])
        self.assertEqual(q.vwap(bars, [0, 3, 1, 0, 2], [1, 1, 1, 2, 2]),
                         [None, 20, 22.5, None, 50])
        self.assertEqual(q.vwap([q.Bar(bars[0].time, 4, 8, 2, 5)], [2]), [5])

    def test_bollinger_population_width(self):
        up, center, low = q.bollinger_bands([1, 2, 3], 3)
        self.assertEqual(center, [None, None, 2])
        self.assertAlmostEqual(up[-1], 2 + 2 * sqrt(2/3))
        self.assertAlmostEqual(low[-1], 2 - 2 * sqrt(2/3))

    def test_stochastic_rsi(self):
        self.assertEqual(q.stochastic_rsi([1, 2, 3, 2, 3], 2, 2),
                         [None, None, None, 0, 100])
        self.assertEqual(q.stochastic_rsi([2]*4, 2, 2)[-1], 50)

    def test_donchian_rolls(self):
        self.assertEqual(q.donchian_channel(candles([8, 4, 6]), 2),
                         ([None, 9, 7], [None, 6, 5], [None, 3, 3]))

    def test_sar_clamp_acceleration_and_flip(self):
        self.assertEqual(q.parabolic_sar(candles([10, 12, 14, 16, 8, 19]), .1, .2),
                         [None, 9, 9, 10.2, 17, 7])

    def test_invalid_params(self):
        for fn in (lambda: q.adx([], 0), lambda: q.macd([], 9, 8),
                   lambda: q.vwap([], [1]), lambda: q.vwap(candles([1]), [-1]),
                   lambda: q.parabolic_sar([], .3, .2),
                   lambda: q.supertrend([], multiplier=0),
                   lambda: q.stochastic_rsi([], window=0),
                   lambda: q.donchian_channel([], 0),
                   lambda: q.bollinger_bands([], deviations=-1)):
            with self.assertRaises(ValueError):
                fn()

    def test_examples_are_causal(self):
        bars = q.load("examples/synthetic.csv")
        for strategy in (trend_filter, breakout, reversion,
                         lambda rows: momentum(rows, [10]*len(rows))):
            with self.subTest(strategy=strategy):
                self.assertIsNone(q.audit(bars[:80], strategy))
                self.assertTrue(q.backtest(bars, strategy(bars))["trades"])
