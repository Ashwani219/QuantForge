from datetime import datetime, timedelta
from unittest import TestCase
from unittest.mock import patch

from quantforge import Bar, audit, backtest, ema_crossover_adx


def candles(closes):
    t = datetime(2026, 1, 2, 9, 15)
    return [
        Bar(t + timedelta(minutes=i), close, close + 1, close - 1, close)
        for i, close in enumerate(closes)
    ]


class CrossoverAdxTests(TestCase):
    prices = [100, 100, 100, 110, 110, 85, 86, 125, 128, 70, 69]

    def test_low_adx_opposite_cross_exits_without_reverse_or_delayed_entry(self):
        rows = candles(self.prices)
        strengths = [None, None, None, 23, 30, 22, 31, 23, 31, 23, 31]
        with patch("quantforge.strategies.adx", return_value=strengths):
            signals = ema_crossover_adx(rows, 1, 2, adx_period=2, adx_min=22)
        self.assertEqual(signals, [0, 0, 0, 1, 1, 0, 0, 1, 1, -1, -1])
        trades = backtest(rows, signals, reenter=False)["trades"]
        self.assertEqual([(t["start"], t["end"], t["side"]) for t in trades],
                         [(4, 6, 1), (8, 10, 1), (10, 10, -1)])

    def test_first_cross_below_threshold_stays_flat_until_a_new_cross(self):
        rows = candles(self.prices)
        strengths = [None, None, None, 20, 80, 40, 80, 30, 80, 50, 80]
        with patch("quantforge.strategies.adx", return_value=strengths):
            signals = ema_crossover_adx(rows, 1, 2, adx_period=2, adx_min=22)
        self.assertEqual(signals[:8], [0, 0, 0, 0, 0, -1, -1, 1])

    def test_waits_for_completed_groups_and_is_prefix_stable(self):
        rows = candles([value for value in self.prices for _ in range(2)])
        strategy = lambda bars: ema_crossover_adx(bars, 1, 2, factor=2, adx_period=2, adx_min=0)
        signals = strategy(rows)
        self.assertIsNone(audit(rows, strategy))
        self.assertEqual(signals[:8], [0] * 7 + [1])
        trade = backtest(rows, signals, reenter=False)["trades"][0]
        self.assertEqual(trade["start"], 8)

    def test_stop_does_not_reopen_until_state_resets_for_crossover(self):
        rows = candles([100] * 8)
        signals = [1, 1, 1, 0, 1, 1, 1, 1]
        once = backtest(rows, signals, stop=0.5, reenter=False)["trades"]
        repeat = backtest(rows, signals, stop=0.5)["trades"]
        self.assertEqual([t["start"] for t in once], [1, 5])
        self.assertEqual([t["start"] for t in repeat], [1, 2, 3, 5, 6, 7])
