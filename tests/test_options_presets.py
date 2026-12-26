import math
import unittest

from quantforge.options_presets import PRESETS, build_preset


class OptionsPresetTests(unittest.TestCase):
    def assert_payoff(self, name, strikes, premiums, points, limits, break_evens):
        strategy = build_preset(name, strikes, premiums, lot_size=10, lots=2)
        self.assertEqual(strategy.profile(spot for spot, _ in points), points)
        summary = strategy.summary()
        self.assertEqual((summary.min_pnl, summary.max_pnl), limits)
        self.assertEqual(summary.break_evens, break_evens)

    def test_long_straddle(self):
        self.assert_payoff(
            "long_straddle", [100], [5, 4], [(91, 0), (100, -180), (109, 0)],
            (-180, math.inf), ((91, 91), (109, 109)),
        )

    def test_bull_call_spread(self):
        self.assert_payoff(
            "bull_call_spread", [100, 120], [8, 3], [(90, -100), (105, 0), (130, 300)],
            (-100, 300), ((105, 105),),
        )

    def test_bear_put_spread(self):
        self.assert_payoff(
            "bear_put_spread", [100, 120], [3, 8], [(90, 300), (115, 0), (130, -100)],
            (-100, 300), ((115, 115),),
        )

    def test_long_strangle(self):
        self.assert_payoff(
            "long_strangle", [90, 110], [2, 3], [(85, 0), (100, -100), (115, 0)],
            (-100, math.inf), ((85, 85), (115, 115)),
        )

    def test_iron_condor_with_unequal_wings(self):
        self.assert_payoff(
            "iron_condor", [80, 90, 110, 125], [1, 4, 5, 2],
            [(75, -80), (84, 0), (100, 120), (116, 0), (130, -180)],
            (-180, 120), ((84, 84), (116, 116)),
        )

    def test_iron_butterfly(self):
        self.assert_payoff(
            "iron_butterfly", [90, 100, 110], [1, 5, 5, 2],
            [(85, -60), (93, 0), (100, 140), (107, 0), (115, -60)],
            (-60, 140), ((93, 93), (107, 107)),
        )

    def test_validates_preset_shapes_and_inputs(self):
        for name, strikes, premiums, kwargs in (
            ("unknown", [100], [1, 2], {}),
            ("long_straddle", [100, 110], [1, 2], {}),
            ("long_straddle", [100], [1], {}),
            ("iron_butterfly", [100, 100, 110], [1, 2, 2, 1], {}),
            ("bull_call_spread", [120, 100], [1, 2], {}),
            ("long_straddle", [100], [1, -1], {}),
            ("long_straddle", [100], [math.nan, 1], {}),
            ("long_straddle", [0], [1, 2], {}),
            ("long_straddle", "100", [1, 2], {}),
            ("long_straddle", 100, [1, 2], {}),
            ("long_straddle", [100], [1, 2], {"lot_size": 0}),
            ("long_straddle", [100], [1, 2], {"lots": 1.5}),
            ("long_straddle", [100], [1, 2], {"lots": True}),
        ):
            with self.subTest(name=name, strikes=strikes, premiums=premiums, kwargs=kwargs):
                with self.assertRaises(ValueError):
                    build_preset(name, strikes, premiums, **kwargs)

    def test_default_presets_are_runnable(self):
        for name, preset in PRESETS.items():
            with self.subTest(name=name):
                self.assertEqual(len(preset.strike_labels), len(preset.strikes))
                self.assertEqual(len(preset.premium_labels), len(preset.premiums))
                self.assertEqual(
                    build_preset(name).summary(),
                    build_preset(name, preset.strikes, preset.premiums).summary(),
                )
        self.assertEqual(build_preset("bull_call_spread").summary().max_pnl, 15)

    def test_reads_public_preset_metadata(self):
        fly = PRESETS["iron_butterfly"]
        self.assertEqual(fly.strike_count, 3)
        self.assertEqual(
            [(leg.kind, leg.side, leg.strike_index) for leg in fly.legs],
            [("put", "long", 0), ("put", "short", 1), ("call", "short", 1),
             ("call", "long", 2)],
        )


if __name__ == "__main__":
    unittest.main()
