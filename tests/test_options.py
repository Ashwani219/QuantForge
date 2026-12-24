import math
import subprocess
import sys
import unittest

from quantforge import OptionLeg, OptionsStrategy


class OptionsTests(unittest.TestCase):
    def test_long_straddle(self):
        strategy = OptionsStrategy([
            OptionLeg("call", "long", 100, 5), OptionLeg("put", "long", 100, 5)
        ], multiplier=10)
        self.assertEqual(strategy.profile([90, 100, 110]), [(90, 0), (100, -100), (110, 0)])
        self.assertEqual(strategy.summary().break_evens, ((90, 90), (110, 110)))
        self.assertEqual(strategy.summary().min_pnl, -100)
        self.assertEqual(strategy.summary().max_pnl, math.inf)

    def test_call_spread_and_reverse_sign(self):
        legs = [OptionLeg("call", "long", 100, 8, 2), OptionLeg("call", "short", 120, 3, 2)]
        strategy = OptionsStrategy(legs, multiplier=5)
        self.assertEqual(strategy.payoff(110), 50)
        s = strategy.summary()
        self.assertEqual((s.min_pnl, s.max_pnl, s.break_evens), (-50, 150, ((105, 105),)))
        short = OptionsStrategy([OptionLeg("call", "short", 100, 3)])
        self.assertEqual(short.summary().min_pnl, -math.inf)
        self.assertEqual(short.summary().max_pnl, 3)

    def test_zero_intervals_and_no_break_even(self):
        self.assertEqual(OptionsStrategy([OptionLeg("call", "long", 100, 0)])
                         .summary().break_evens, ((0, 100),))
        self.assertEqual(OptionsStrategy([OptionLeg("put", "long", 100, 0)])
                         .summary().break_evens, ((100, None),))
        equal = OptionsStrategy([OptionLeg("call", "long", 100, 0.1),
                                 OptionLeg("call", "short", 100, 0.1)])
        self.assertEqual(equal.summary().break_evens, ((0, None),))
        self.assertEqual(OptionsStrategy([OptionLeg("put", "long", 100, 101)])
                         .summary().break_evens, ())

    def test_validation(self):
        for values in [("stock", "long", 100, 2), ("call", "bad", 100, 2),
                       ("call", "long", 0, 2), ("call", "long", 100, -1),
                       ("call", "long", math.nan, 2), ("call", "long", 100, 2, True)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                OptionLeg(*values)
        with self.assertRaises(ValueError):
            OptionsStrategy([])
        leg = OptionLeg("call", "long", 100, 2)
        with self.assertRaises(ValueError):
            OptionsStrategy([leg], multiplier=0)
        with self.assertRaises(ValueError):
            OptionsStrategy([leg]).payoff(-1)

    def test_documented_examples(self):
        result = subprocess.run([sys.executable, "-m", "examples.options"],
                                check=True, capture_output=True, text=True)
        self.assertIn("Long straddle", result.stdout)
        self.assertIn("Bull call spread", result.stdout)
