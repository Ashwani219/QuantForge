import json
import unittest
from datetime import datetime
from http.client import HTTPConnection
from threading import Thread

from quantforge.dashboard import DashboardHandler, HOST, ThreadingHTTPServer, run_backtest
from quantforge.engine import backtest
from quantforge.india import prepare

CONFIG = dict(exchange="NSE", instrument="NIFTY", session=["09:15", "09:20"],
              minutes=1, contracts=[dict(effective="2025-12-01", lot_size=10,
                                      multiplier=2, tick_size=0.5)])


def fixture(days=(5,), minutes=(15, 16, 17, 18, 19)):
    return ("Date,Time,Open,High,Low,Close,Volume,Open Interest,Symbol\n" +
            "".join(f"{d:02}/01/2026,09:{m}, {m + 85}, {m + 87}, {m + 84}, {m + 86},20,40,NIFTY\n"
                    for d in days for m in minutes))


def execute(text, cfg, direction=1, **options):
    bars, _, controls = prepare(text, cfg)
    controls.pop("interval")
    if controls.pop("blocked"):
        raise AssertionError("unexpectedly blocked")
    return backtest(bars, [direction] * len(bars), **controls, **options)


class IndiaTest(unittest.TestCase):
    def test_broker_preview_and_signed_pnl(self):
        _, p, _ = prepare(fixture(), CONFIG)
        self.assertEqual((p["count"], p["timeframe_minutes"], p["missing"]), (5, 1, 0))
        self.assertEqual(p["last_rows"][4]["open_interest"], 40)
        self.assertEqual(p["first_rows"][0]["volume"], 20)
        result = execute(fixture(), CONFIG, lots=2, fee=1)
        self.assertEqual(result["trades"], [
            dict(start=1, end=4, side=1, entry=101, exit=105, pnl=156, reason="square-off")])
        self.assertEqual(result["net"], 156)
        self.assertEqual(execute(fixture(), CONFIG, -1)["net"], -80)

    def test_open_time_window_and_adverse_tick_rounding(self):
        cfg = dict(CONFIG, entry_start="09:17", entry_end="09:18", square_off="09:19")
        result = execute(fixture(), cfg, slip=0.1)
        trade, = result["trades"]
        self.assertEqual((trade["start"], trade["end"], trade["entry"], trade["exit"]), (2, 3, 102.5, 103.5))
        self.assertEqual(trade["pnl"], 20)

    def test_tradingview_and_mt5(self):
        text = "\ufefftime,open,high,low,close,Volume\n2026-01-05T03:45:00Z,100,102,99,101,1"
        bars, p, _ = prepare(text, CONFIG)
        self.assertEqual(bars[0].time.isoformat(), "2026-01-05T09:15:00+05:30")
        self.assertTrue(any("open interest" in w for w in p["warnings"]))
        epoch = int(datetime.fromisoformat("2026-01-05T03:45:00+00:00").timestamp())
        self.assertEqual(prepare(text.replace("2026-01-05T03:45:00Z", str(epoch * 1000)), CONFIG)[0], bars)
        mt = "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\n2026.01.05\t05:45:00\t100\t102\t99\t101\t17\t2\n"
        parsed, p, _ = prepare(mt, dict(CONFIG, timezone="+02:00"))
        self.assertEqual(parsed, bars)
        self.assertEqual(p["first_rows"][0]["volume"], 2)

    def test_quality_checks(self):
        data = fixture()
        header, first, second, *_ = data.splitlines()
        for rows, pattern in [(first+"\n"+first, "duplicate"), (second+"\n"+first, "out of order"),
                              (first.replace("102", "99"), "Invalid candle range")]:
            with self.subTest(pattern=pattern), self.assertRaisesRegex(ValueError, pattern):
                prepare(header+"\n"+rows, CONFIG)
        _, p, _ = prepare(fixture(minutes=(15, 16, 18, 19)), CONFIG)
        self.assertEqual(p["missing"], 1)
        self.assertEqual(len(p["first_rows"]), 4)
        self.assertEqual(len(p["last_rows"]), 4)

    def test_calendar_holidays_weekends_and_special_sessions(self):
        _, p, _ = prepare(fixture((9, 13)), dict(CONFIG, calendar={"2026-01-12": None}))
        self.assertEqual(p["missing"], 0)
        _, p, _ = prepare(fixture((9, 13)), CONFIG)
        self.assertEqual(p["missing"], 5)
        with self.assertRaisesRegex(ValueError, "outside"):
            prepare(fixture((10,)), CONFIG)
        prepare(fixture((10,)), dict(CONFIG, calendar={"2026-01-10": ["09:15", "09:20"]}))
        with self.assertRaisesRegex(ValueError, "outside"):
            prepare(fixture((5,)), dict(CONFIG, calendar={"2026-01-05": None}))

    def test_historical_lots_and_positional_expiry(self):
        changes = CONFIG["contracts"] + [dict(CONFIG["contracts"][0], effective="2026-01-06", lot_size=20)]
        cfg = dict(CONFIG, contracts=changes, expiry="2026-01-06")
        t = execute(fixture((5, 6)), cfg)["trades"]
        self.assertEqual([x["pnl"] for x in t], [80, 160])
        self.assertEqual([x["reason"] for x in t], ["square-off", "expiry"])
        t = execute(fixture((5, 6)), dict(cfg, day_mode="positional"))["trades"]
        self.assertEqual(len(t), 1)
        self.assertEqual((t[0]["pnl"], t[0]["reason"]), (80, "expiry"))
        with self.assertRaisesRegex(ValueError, "after futures expiry"):
            prepare(fixture((5, 6, 7)), cfg)
        with self.assertRaisesRegex(ValueError, "one symbol"):
            prepare(fixture().replace("NIFTY", "BANKNIFTY", 1), CONFIG)
        expiry_data = fixture().splitlines()
        tagged = expiry_data[0] + ",Expiry Date\n" + "\n".join(x + ",05-Jan-2026" for x in expiry_data[1:])
        self.assertEqual(execute(tagged, dict(CONFIG, day_mode="positional"))["trades"][0]["reason"], "expiry")

    def test_missing_cutoff_does_not_make_a_fill(self):
        _, p, ctl = prepare(fixture((5, 6), (15, 16, 17, 18)), CONFIG)
        self.assertTrue(ctl["blocked"])
        self.assertTrue(any("Missing square-off" in w for w in p["warnings"]))
        with self.assertRaisesRegex(ValueError, "Cannot run"):
            run_backtest(dict(csv=fixture((5, 6), (15, 16, 17, 18)), india=CONFIG))

    def test_mcx_custom_instrument_and_hours(self):
        data = "time,open,high,low,close\n2026-01-05T23:29:00,100,102,99,101\n"
        cfg = dict(exchange="MCX", instrument="MY FUTURE", minutes=1, contracts=CONFIG["contracts"])
        self.assertEqual(prepare(data, cfg)[1]["instrument"], "MY FUTURE")
        with self.assertRaisesRegex(ValueError, "outside"):
            prepare(data.replace("23:29", "23:45"), cfg)
        self.assertEqual(prepare(data.replace("23:29", "23:45"), dict(cfg, session=["09:00", "23:55"]))[1]["exchange"], "MCX")

    def test_dashboard_preview_and_backtest_http(self):
        with ThreadingHTTPServer((HOST, 0), DashboardHandler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            connection = HTTPConnection(HOST, server.server_port, timeout=3)
            try:
                connection.request("GET", "/api/india/instruments")
                response = connection.getresponse()
                self.assertIn("GOLDGUINEA", json.loads(response.read())["MCX"])
                for endpoint in ("india/preview", "backtest"):
                    payload = dict(csv=fixture(), india=CONFIG)
                    if endpoint == "backtest":
                        payload.update(fast=2, slow=3)
                    connection.request("POST", f"/api/{endpoint}", json.dumps(payload), {"Content-Type": "application/json"})
                    response = connection.getresponse()
                    result = json.loads(response.read())
                    self.assertEqual(response.status, 200, result)
                    if endpoint == "backtest":
                        self.assertEqual(result["currency"], "INR")
                        self.assertEqual(result["trades"][0]["reason"], "square-off")
                    else:
                        self.assertEqual(result["count"], 5)
            finally:
                connection.close()
                server.shutdown()
