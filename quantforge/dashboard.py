"""Serve a local, offline strategy backtest dashboard using Quantora's engine."""

import argparse
import csv
import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

from . import backtest, load
from .indicators import _trend_details
from .strategies import _crossover_details


from .performance import performance
from .indicators import ema, rsi
from .advanced import macd
from .engine import _resample_with_indices
from .india import INSTRUMENTS, prepare

HOST = "127.0.0.1"
PORT = 8766
MAX_BODY = 2 * 1024 * 1024
MAX_BARS = 20_000
ROOT = Path(__file__).resolve().parent
FILES = {
    "/": (ROOT / "dashboard.html", "text/html; charset=utf-8"),
    "/dashboard.js": (ROOT / "dashboard.js", "text/javascript; charset=utf-8"),
    "/dashboard.css": (ROOT / "dashboard.css", "text/css; charset=utf-8"),
    "/api/sample": (ROOT.parent / "examples" / "synthetic.csv", "text/csv; charset=utf-8"),
}
DEFAULTS = dict(strategy="ema_trend", adx_period=14, adx_min=22, fast=9, slow=21, factor=1, capital=100000, lots=1,
                multiplier=1, fee=0, slip=0, stop=None, target=None, trail=None, breakeven=None, confirm="none")


def india_preview(payload):
    if not isinstance(payload, dict) or payload.keys() != {"csv", "india"}:
        raise ValueError("Supply CSV text and Indian market settings")
    try:
        _, preview, _ = prepare(payload["csv"], payload["india"])
    except csv.Error as error:
        raise ValueError(f"Invalid CSV: {error}") from None
    return preview


def run_backtest(payload):
    """Validate upload/settings and return the same simulation as the CLI."""
    if not isinstance(payload, dict) or payload.keys() - (DEFAULTS.keys() | {"csv", "india"}):
        raise ValueError("Expected an object with csv and supported backtest settings")
    csv_text = payload.get("csv")
    if not isinstance(csv_text, str) or not csv_text.strip():
        raise ValueError("Supply a nonempty CSV text string")
    settings = {**DEFAULTS, **{k: payload[k] for k in DEFAULTS if k in payload}}
    for key in ("fast", "slow", "factor", "lots"):
        value = settings[key]
        if type(value) is not int or not 1 <= value <= MAX_BARS:
            raise ValueError(f"{key} must be an integer from 1 to {MAX_BARS}")
    if settings["fast"] >= settings["slow"]:
        raise ValueError("The fast EMA period must be smaller than the slow period")
    for key in ("capital", "multiplier", "fee", "slip", "stop", "target", "trail", "breakeven"):
        value = settings[key]
        if key in ("stop", "target", "trail", "breakeven") and value is None:
            continue
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"{key} must be a finite number")
        if value < 0 or (value == 0 and key not in ("fee", "slip")):
            raise ValueError(f"{key} must be {'nonnegative' if key in ('fee', 'slip') else 'positive'}")

    strategy = settings.pop("strategy")
    adx_period, adx_min = settings.pop("adx_period"), settings.pop("adx_min")
    if strategy not in ("ema_trend", "ema_crossover_adx"):
        raise ValueError("Select a supported strategy")
    if strategy == "ema_crossover_adx":
        if type(adx_period) is not int or not 2 <= adx_period <= MAX_BARS:
            raise ValueError(f"ADX period must be an integer from 2 to {MAX_BARS}")
        if type(adx_min) not in (int, float) or not 0 <= adx_min <= 100:
            raise ValueError("ADX threshold must be between 0 and 100")

    preview, execution, interval = None, {}, None
    if "india" in payload:
        try:
            bars, preview, execution = prepare(csv_text, payload["india"])
        except csv.Error as error:
            raise ValueError(f"Invalid CSV: {error}") from None
        if execution.pop("blocked"):
            raise ValueError("Cannot run this dataset. " + " ".join(preview["warnings"]))
        interval = execution.pop("interval")
    else:
        # Reuse the public loader unchanged. The temporary CSV is deleted before
        # calculation; no uploads, results, or request bodies are retained.
        try:
            with TemporaryDirectory(prefix="quantforge-") as folder:
                filename = Path(folder) / "bars.csv"
                filename.write_text(csv_text, encoding="utf-8", newline="")
                bars = load(filename)
        except csv.Error as error:
            raise ValueError(f"Invalid CSV: {error}") from None
        except KeyError:
            raise ValueError("CSV needs time, open, high, low and close columns") from None
        except TypeError:
            raise ValueError("Use complete OHLC rows and timestamps in one timezone") from None
    if len(bars) > MAX_BARS:
        raise ValueError(f"CSV can contain at most {MAX_BARS:,} candles")
    fast, slow, factor = (settings.pop(key) for key in ("fast", "slow", "factor"))
    crossover = strategy == "ema_crossover_adx"
    if crossover:
        signals, warnings = _crossover_details(bars, fast, slow, factor, adx_period, adx_min, interval)
    else:
        signals, warnings = _trend_details(bars, fast, slow, factor, interval)
    confirm = settings.pop("confirm")
    if confirm not in ("none", "rsi", "macd", "both"):
        raise ValueError("Unknown confirmation")
    groups, indices, _ = _resample_with_indices(bars, factor, interval)
    prices = [b.close for b in groups]
    momentum = rsi(prices)
    hist = macd(prices)[2]
    overlays = []
    for period in (fast, slow):
        line = [None] * len(bars)
        for i, value in enumerate(ema(prices, period)):
            right = indices[i+1] if i+1 < len(indices) else len(bars)
            line[indices[i]:right] = [value] * (right - indices[i])
        overlays.append(line)
    if confirm != "none":
        previous = active = 0
        for i, left in enumerate(indices):
            desired = signals[left]
            if not crossover or desired != previous:
                passes = True
                if confirm in ("rsi", "both"):
                    passes = momentum[i] is not None and (momentum[i] - 50) * desired > 0
                if confirm in ("macd", "both"):
                    passes = passes and i >= 25 and hist[i] * desired > 0
                active = desired if passes else 0
            previous = desired
            right = indices[i+1] if i+1 < len(indices) else len(bars)
            signals[left:right] = [active] * (right - left)
    run = backtest(bars, signals, reenter=not crossover, **execution, **settings)
    return {
        **run, **performance(run, bars, settings["capital"]), "overlays": overlays,
        "strategy": strategy,
        "capital": settings["capital"],
        "warnings": warnings + (preview["warnings"] if preview else []),
        "currency": "INR" if preview else None,
        "bars": [
            {"time": b.time.isoformat(), "open": b.open, "high": b.high,
             "low": b.low, "close": b.close}
            for b in bars
        ],
    }


class DashboardHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(10)
        super().setup()

    def log_message(self, fmt, *args):
        pass  # Do not log upload content or user paths.

    def _send(self, status, mime, data):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status, data):
        raw = json.dumps(data, allow_nan=False, separators=(",", ":")).encode("utf-8")
        self._send(status, "application/json; charset=utf-8", raw)

    def _local_request(self):
        port = self.server.server_address[1]
        host = self.headers.get("Host", "")
        origins = self.headers.get_all("Origin") or []
        if (self.headers.get_all("Host") != [host]
                or host not in {f"{HOST}:{port}", f"localhost:{port}"}
                or (origins and origins != [f"http://{host}"])
                or self.headers.get("Sec-Fetch-Site") == "cross-site"):
            self._json(403, {"error": "Open the dashboard directly on this computer"})
            return False
        return True

    def do_GET(self):
        if not self._local_request():
            return
        if self.path == "/api/india/instruments":
            self._json(200, INSTRUMENTS)
            return
        asset = FILES.get(self.path.split("?", 1)[0])
        if asset is None:
            self._json(404, {"error": "Not found"})
            return
        path, mime = asset
        try:
            data = path.read_bytes()
        except OSError:
            self._json(404, {"error": "Dashboard resource is missing"})
            return
        self._send(200, mime, data)

    def do_POST(self):
        if not self._local_request():
            return
        if self.path not in ("/api/backtest", "/api/india/preview"):
            self._json(404, {"error": "Not found"})
            return
        try:
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Use Content-Type: application/json")
            lengths = self.headers.get_all("Content-Length") or []
            if len(lengths) != 1 or self.headers.get("Transfer-Encoding") is not None:
                raise ValueError("Expected one bounded request body")
            if not lengths[0].isascii() or not lengths[0].isdigit():
                raise ValueError("Invalid Content-Length")
            length = int(lengths[0])
            if not 0 < length <= MAX_BODY:
                raise ValueError("Request must be at most 2 MiB")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("Incomplete request body")
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeError, json.JSONDecodeError, RecursionError):
                raise ValueError("Invalid JSON request") from None
            result = (run_backtest(payload) if self.path == "/api/backtest"
                      else india_preview(payload))
            self._json(200, result)
        except (ValueError, OverflowError, TimeoutError) as error:
            self._json(400, {"error": str(error) or "Invalid backtest request"})


def main():
    parser = argparse.ArgumentParser(description="Quantora local EMA backtest dashboard")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    with ThreadingHTTPServer((HOST, args.port), DashboardHandler) as server:
        print(f"Open http://{HOST}:{args.port}/ (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
