import json
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from quantforge import backtest, load, trend
from quantforge.dashboard import DashboardHandler, MAX_BODY


SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "synthetic.csv"


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), DashboardHandler)
        cls.address = cls.server.server_address
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=2)
        cls.server.server_close()

    def request(self, method, path, *, body=None, headers=None):
        with_connection = HTTPConnection(*self.address, timeout=5)
        try:
            with_connection.request(method, path, body=body, headers=headers or {})
            response = with_connection.getresponse()
            return response.status, response.getheader("Content-Type"), response.read()
        finally:
            with_connection.close()

    def post(self, payload):
        status, _, raw = self.request("POST", "/api/backtest", body=json.dumps(payload),
                                      headers={"Content-Type": "application/json"})
        return status, json.loads(raw)

    def test_api_matches_engine_trade_for_trade(self):
        settings = dict(fast=3, slow=9, factor=5, capital=75_000, lots=2, multiplier=10,
                        fee=0.5, slip=0.1, stop=12, target=24)
        status, data = self.post({"csv": SAMPLE.read_text(encoding="utf8"), **settings})
        bars = load(SAMPLE)
        signals = trend(bars, settings.pop("fast"), settings.pop("slow"), settings.pop("factor"))
        expected = backtest(bars, signals, **settings)
        self.assertEqual(status, 200)
        self.assertTrue(expected["trades"])
        self.assertEqual(len(data["bars"]), len(bars))
        self.assertEqual(data["bars"][0]["time"], bars[0].time.isoformat())
        self.assertEqual(data["bars"][0]["open"], bars[0].open)
        self.assertEqual(data["capital"], 75_000)
        for key in ("trades", "equity", "net", "drawdown"):
            self.assertEqual(data[key], expected[key])

    def test_example_csv_and_default_settings(self):
        status, mime, csv_data = self.request("GET", "/api/sample")
        self.assertEqual(status, 200)
        self.assertTrue(mime.startswith("text/csv"))
        self.assertEqual(csv_data, SAMPLE.read_bytes())
        status, data = self.post({"csv": csv_data.decode("utf-8")})
        self.assertEqual(status, 200)
        self.assertEqual(data["capital"], 100_000)
        self.assertEqual(len(data["equity"]), len(data["bars"]))

    def test_warm_up_warning_distinguishes_no_trades_from_a_full_run(self):
        status, data = self.post({"csv": SAMPLE.read_text(encoding="utf8"), "factor": 30})
        self.assertEqual(status, 200)
        self.assertEqual(data["trades"], [])
        self.assertIn("12 of 21 completed signal candles", data["warnings"][0])

    def test_reports_gap_and_discards_incomplete_group(self):
        csv = (
            "time,open,high,low,close\n"
            "2026-01-01T15:28:00,100,101,99,100\n"
            "2026-01-01T15:29:00,101,102,100,101\n"
            "2026-01-02T09:15:00,102,103,101,102\n"
            "2026-01-02T09:16:00,103,104,102,103\n"
            "2026-01-02T09:17:00,104,105,103,104\n"
        )
        status, data = self.post({"csv": csv, "fast": 1, "slow": 2, "factor": 3})
        self.assertEqual(status, 200)
        self.assertIn("Detected 1 candle gap", data["warnings"][0])
        self.assertIn("1 of 2 completed signal candles", data["warnings"][1])

    def test_warns_when_warm_up_finishes_on_last_candle(self):
        status, data = self.post({"csv": SAMPLE.read_text(encoding="utf8"), "slow": 360})
        self.assertEqual(status, 200)
        self.assertEqual(data["trades"], [])
        self.assertIn("No next candle", data["warnings"][0])

    def test_crossover_adx_runs_with_default_preset_settings(self):
        status, data = self.post({"csv": SAMPLE.read_text(encoding="utf8"),
                                  "strategy": "ema_crossover_adx"})
        self.assertEqual(status, 200)
        self.assertEqual(data["strategy"], "ema_crossover_adx")
        self.assertEqual(len(data["trades"]), 7)
        self.assertEqual((data["trades"][0]["start"], data["trades"][0]["side"]), (53, -1))
        self.assertAlmostEqual(data["net"], 133.43)
        self.assertEqual(data["warnings"], [])

    def test_crossover_adx_reports_warmup_and_filters_out_all_trades_at_100(self):
        csv = SAMPLE.read_text(encoding="utf8")
        status, data = self.post({"csv": csv, "strategy": "ema_crossover_adx", "factor": 30})
        self.assertEqual(status, 200)
        self.assertIn("12 of 28 completed signal candles", data["warnings"][0])
        status, data = self.post({"csv": csv, "strategy": "ema_crossover_adx", "adx_min": 100})
        self.assertEqual(status, 200)
        self.assertEqual(data["trades"], [])
        self.assertIn("No confirmed crossover", data["warnings"][0])

    def test_crossover_adx_rejects_invalid_settings(self):
        csv = SAMPLE.read_text(encoding="utf8")
        for key, value in (("adx_period", True), ("adx_period", 1), ("adx_min", "22"),
                           ("adx_min", -1), ("adx_min", 101), ("strategy", "unknown")):
            with self.subTest(key=key, value=value):
                payload = {"csv": csv, "strategy": "ema_crossover_adx", key: value}
                status, data = self.post(payload)
                self.assertEqual(status, 400)
                self.assertIn("error", data)

    def test_bad_uploads_and_settings(self):
        good = "time,open,high,low,close\n2026-01-01T00:00:00,100,105,98,101\n"
        for data in ({}, [], {"csv": "timestamp,x\n2026-01-01,1"}, {"csv": good + good.splitlines()[1]},
                     {"csv": good, "fast": True}, {"csv": good, "fast": 21},
                     {"csv": good, "lots": 1.5}, {"csv": good, "capital": 0},
                     {"csv": good, "fee": -1}, {"csv": good, "slip": float("inf")},
                     {"csv": good, "stop": 0}, {"csv": good, "unknown": 1}):
            with self.subTest(data=data):
                status, error = self.post(data)
                self.assertEqual(status, 400)
                self.assertTrue(error["error"])

    def test_rejects_mixed_timestamp_awareness(self):
        status, error = self.post({"csv": (
            "time,open,high,low,close\n"
            "2026-01-01T00:00:00+00:00,100,105,98,101\n"
            "2026-01-01T00:01:00,101,105,98,101\n"
        )})
        self.assertEqual(status, 400)
        self.assertIn("timezone", error["error"])

    def test_nonfinite_engine_output_returns_bad_request(self):
        status, error = self.post({"csv": SAMPLE.read_text(encoding="utf8"),
                                   "lots": 100, "multiplier": 1e308})
        self.assertEqual(status, 400)
        self.assertTrue(error["error"])

    def test_excessive_json_nesting_returns_bad_request(self):
        nested = "[" * 2_000 + "]" * 2_000
        status, _, body = self.request("POST", "/api/backtest", body=nested,
                                      headers={"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertTrue(json.loads(body)["error"])

    def test_does_not_read_an_oversized_body(self):
        status, _, body = self.request("POST", "/api/backtest", body=b"", headers={
            "Content-Type": "application/json", "Content-Length": str(MAX_BODY + 1),
        })
        self.assertEqual(status, 400)
        self.assertIn("2 MiB", json.loads(body)["error"])

    def test_host_and_origin_must_be_local(self):
        for headers in ({"Host": "example.test"}, {"Origin": "https://example.test"},
                        {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(headers=headers):
                status, _, _ = self.request("GET", "/api/sample", headers=headers)
                self.assertEqual(status, 403)
        status, _, _ = self.request("GET", "/not-a-file")
        self.assertEqual(status, 404)

    def test_rejects_non_json_content_type(self):
        status, _, _ = self.request("POST", "/api/backtest", body="csv=bad",
                                   headers={"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()
