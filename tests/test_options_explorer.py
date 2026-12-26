import json
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

from quantforge.options_explorer import ExplorerHandler, payoff_data, preset_data


class OptionsExplorerTest(unittest.TestCase):
    def test_every_preset_is_renderable(self):
        presets = preset_data()
        self.assertEqual(len(presets), 6)
        for preset in presets:
            with self.subTest(preset=preset["id"]):
                self.assertEqual(len(preset["strikes"]), len(preset["strike_labels"]))
                self.assertEqual(len(preset["premiums"]), len(preset["premium_labels"]))
                data = payoff_data({
                    "preset": preset["id"],
                    "strikes": list(preset["strikes"]),
                    "premiums": list(preset["premiums"]),
                })
                self.assertGreater(data["end"], data["start"])
                prices = {spot for spot, pnl in data["points"]}
                self.assertTrue({0, data["start"], data["end"], *preset["strikes"]} <= prices)
                json.dumps(data, allow_nan=False)

    def test_spread_metrics_use_position_size(self):
        data = payoff_data({
            "preset": "bull_call_spread", "strikes": [100, 120],
            "premiums": [8, 3], "lot_size": 50, "lots": 2,
        })
        self.assertEqual((data["minimum"], data["maximum"]), (-500, 1500))
        self.assertEqual(data["break_evens"], ((105, 105),))
        self.assertEqual(dict(data["points"])[105], 0)

    def test_straddle_unlimited_profit_translates_to_json_null(self):
        data = payoff_data({
            "preset": "long_straddle", "strikes": [100], "premiums": [5, 5],
        })
        self.assertEqual(data["minimum"], -10)
        self.assertIsNone(data["maximum"])
        self.assertEqual(data["break_evens"], ((90, 90), (110, 110)))
        self.assertIsNone(json.loads(json.dumps(data, allow_nan=False))["maximum"])

    def test_entire_flat_break_even_interval_is_returned(self):
        data = payoff_data({
            "preset": "bull_call_spread", "strikes": [100, 120], "premiums": [3, 3],
        })
        self.assertEqual(data["break_evens"], ((0, 100),))

    def test_invalid_inputs_report_errors(self):
        defaults = {"preset": "bull_call_spread", "strikes": [100, 120], "premiums": [8, 3]}
        for overrides in [
            {"strikes": [120, 100]}, {"strikes": [0, 100]}, {"premiums": [-1, 3]},
            {"premiums": [float("nan"), 3]}, {"lot_size": True}, {"lots": 1.5},
            {"preset": "missing"},
        ]:
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                payoff_data(defaults | overrides)

    def test_http_entry_points(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), ExplorerHandler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            try:
                conn.request("GET", "/")
                page = conn.getresponse()
                self.assertEqual(page.status, 200)
                self.assertIn(b"Options payoff explorer", page.read())
                conn.request("GET", "/explorer.js")
                script = conn.getresponse()
                self.assertEqual(script.status, 200)
                self.assertIn(b"/api/payoff", script.read())
                conn.request("GET", "/api/presets")
                presets = conn.getresponse()
                self.assertEqual(presets.status, 200)
                self.assertEqual(len(json.loads(presets.read())), 6)
                data = {"preset": "bull_call_spread", "strikes": [100, 120], "premiums": [8, 3]}
                conn.request("POST", "/api/payoff", json.dumps(data), {"Content-Type": "application/json"})
                payoff = conn.getresponse()
                self.assertEqual(payoff.status, 200)
                self.assertEqual(json.loads(payoff.read())["maximum"], 15)
                conn.request("POST", "/api/payoff", "not json", {"Content-Type": "application/json"})
                invalid = conn.getresponse()
                self.assertEqual(invalid.status, 400)
                self.assertEqual(json.loads(invalid.read())["error"], "Invalid JSON.")
            finally:
                conn.close()
                server.shutdown()
                thread.join(timeout=3)
