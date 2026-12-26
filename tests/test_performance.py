import unittest
from datetime import datetime, timedelta
from pathlib import Path
from quantforge import Bar, backtest
from quantforge.dashboard import run_backtest
from quantforge.performance import performance


def bar(i, o, h, l, c):
    return Bar(datetime(2026, 1, 31)+timedelta(days=i), o, h, l, c)


class Analytics(unittest.TestCase):
    def test_trailing_only_after_close(self):
        bars = [bar(0,100,100,100,100), bar(1,100,110,99,109), bar(2,109,110,103,104)]
        t = backtest(bars,[1]*3,trail=5)["trades"][0]
        self.assertEqual((t["end"], t["exit"]), (2,105))

    def test_short_breakeven_gap(self):
        bars = [bar(0,100,100,100,100), bar(1,100,101,91,92), bar(2,103,104,99,100)]
        t = backtest(bars,[-1]*3,breakeven=7)["trades"][0]
        self.assertEqual((t["reason"], t["exit"]), ("gap stop",103))

    def test_metrics(self):
        bars = [bar(i,1,1,1,1) for i in range(3)]
        result = performance(dict(equity=[110,120,115],trades=[dict(pnl=x) for x in [10,10,-5]]),bars,100)
        self.assertEqual(result["metrics"]["Profit factor"],4)
        self.assertEqual(result["metrics"]["Longest win streak"],2)
        self.assertEqual(result["metrics"]["Expectancy"],5)
        self.assertAlmostEqual(result["monthly"]["2026-02"],100*5/110)
        self.assertIsNotNone(result["metrics"]["Sortino"])

    def test_combined_confirmations(self):
        data = Path("examples/synthetic.csv").read_text()
        for confirm in ("rsi","macd","both"):
            run = run_backtest(dict(csv=data,confirm=confirm,factor=3,trail=10))
            self.assertEqual(len(run["overlays"][0]),360)
            self.assertIsNone(run["overlays"][0][1])
            self.assertIsNone(run["metrics"]["Sharpe"])
            self.assertAlmostEqual(sum(run["daily"].values()),run["net"])
        with self.assertRaises(ValueError):
            run_backtest(dict(csv=data,trail=-2))
