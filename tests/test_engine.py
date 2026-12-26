from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from quantforge import Bar, audit, atr, backtest, contracts, ema, load, resample, rsi, spread, trend


def bar(i, o, h=None, l=None, c=None):
    return Bar(datetime(2026, 1, 1) + timedelta(minutes=i), o, h or o, l or o, c or o)


class Simulation(unittest.TestCase):
    def setUp(self):
        self.bars = [bar(0, 100), bar(1, 110), bar(2, 115)]

    def test_next_open_and_liquidation(self):
        result = backtest(self.bars, [1, 1, -1])
        self.assertEqual(result["net"], 5)
        self.assertEqual(result["trades"][0]["reason"], "end")

    def test_round_trip_costs(self):
        result = backtest(self.bars, [1, 0, 0], lots=2, multiplier=10, fee=1, slip=.5)
        self.assertEqual(result["net"], 76)
        self.assertEqual(result["equity"][-1], 100076)

    def test_reverse(self):
        result = backtest(self.bars + [bar(3, 112)], [1, -1, -1, 0])
        self.assertEqual(result["net"], 8)
        self.assertEqual(len(result["trades"]), 2)

    def test_ambiguous_candle(self):
        result = backtest([bar(0, 10), bar(1, 10, 15, 5)], [-1, 0], stop=2, target=3)
        self.assertEqual(result["net"], -2)

    def test_gap(self):
        result = backtest(self.bars, [-1, -1, 0], stop=2, capital=100)
        self.assertEqual(result["drawdown"], 5)
        self.assertEqual(result["trades"][0]["reason"], "gap stop")

    def test_size(self):
        self.assertEqual(contracts(100, 3, 10, 1, .5), 2)

    def test_validation(self):
        with self.assertRaises(ValueError):
            bar(0, 10, 9)
        with self.assertRaises(ValueError):
            backtest(self.bars[::-1], [0]*3)
        with self.assertRaises(ValueError):
            backtest(self.bars, [1]*3, fee=-1)

    def test_load_accepts_equivalent_utc_suffixes(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "bars.csv"
            path.write_text(
                "time,open,high,low,close\n"
                "2026-01-01T00:00:00Z,100,101,99,100\n"
                "2026-01-01T00:01:00+00:00,101,102,100,101\n",
                encoding="utf-8",
            )
            rows = load(path)
        self.assertEqual(rows[0].time, datetime(2026, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(rows[0].time.tzinfo, timezone.utc)
        self.assertEqual(rows[1].time - rows[0].time, timedelta(minutes=1))

    def test_groups(self):
        self.assertEqual(len(resample(self.bars, 2)), 1)
        self.assertEqual(trend(self.bars + [bar(3, 125)], 1, 2, 2), [0, 0, 0, 1])

    def test_groups_never_combine_sessions(self):
        bars = [bar(i, i + 100) for i in (0, 1, 2, 1440, 1441, 1442, 1443, 1444)]
        groups = resample(bars, 5)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].open, bars[3].open)
        self.assertEqual(groups[0].time, bars[-1].time)

    def test_signal_waits_for_actual_group_close_after_gap(self):
        bars = [bar(i, i + 100) for i in (0, 1, 2, 4, 5, 6, 7)]
        strategy = lambda rows: trend(rows, 1, 2, 2)
        self.assertEqual(strategy(bars), [0, 0, 0, 0, 1, 1, 1])
        self.assertIsNone(audit(bars, strategy))

    def test_rejects_irregular_leading_interval(self):
        bars = [bar(i, i + 100) for i in (0, 120, 121, 122)]
        with self.assertRaisesRegex(ValueError, "shorter than the first"):
            resample(bars, 2)

    def test_continuous_midnight_does_not_split_a_group(self):
        bars = [bar(i, i + 100) for i in (1438, 1439, 1440, 1441, 1442)]
        self.assertEqual(resample(bars, 5)[0].time, bars[-1].time)

    def test_spread(self):
        prices = spread([(1, self.bars), (-1, [bar(i, 90) for i in range(3)])])
        self.assertEqual(prices[1].open, 20)
        with self.assertRaises(ValueError):
            spread([(1, self.bars), (-1, self.bars[1:])])

    def test_indicators(self):
        self.assertEqual(ema([2, 5], 2), [2, 4])
        self.assertEqual(rsi([1, 2, 3], 2), [None, None, 100])
        self.assertEqual(atr(self.bars, 2), [None, 5, 5])

    def test_future_leak(self):
        self.assertEqual(audit(self.bars, lambda rows: [rows[-1].close]*len(rows)), 1)

    def test_example(self):
        bars = load("examples/synthetic.csv")
        self.assertIsNone(audit(bars, trend))
        result = backtest(bars, trend(bars), multiplier=10, fee=.5, slip=.1)
        self.assertAlmostEqual(result["net"], 1982.4)
