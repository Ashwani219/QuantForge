"""Serve the educational expiry payoff explorer on the local computer."""
import argparse
import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .options_presets import PRESETS, build_preset

ASSETS = Path(__file__).resolve().parent
PAGES = {
    "/": ("options_explorer.html", "text/html; charset=utf-8"),
    "/explorer.js": ("options_explorer.js", "text/javascript; charset=utf-8"),
}


def preset_data():
    return [
        {
            "id": name,
            "label": preset.label,
            "strikes": preset.strikes,
            "premiums": preset.premiums,
            "strike_labels": preset.strike_labels,
            "premium_labels": preset.premium_labels,
        }
        for name, preset in PRESETS.items()
    ]


def _amounts(payload, key):
    values = payload.get(key)
    if not isinstance(values, list) or len(values) > 4:
        raise ValueError(f"{key.capitalize()} must be a list of up to four numbers.")
    if any(
        type(value) not in (int, float) or not 0 <= value <= 1e12
        for value in values
    ):
        raise ValueError(f"{key.capitalize()} must be finite numbers between 0 and 1 trillion.")
    return values


def payoff_data(payload):
    """Compute plotted knots and analytical bounds using the same Python model."""
    if not isinstance(payload, dict):
        raise ValueError("Provide a JSON object.")
    name = payload.get("preset")
    if not isinstance(name, str) or name not in PRESETS:
        raise ValueError("Choose an available preset.")
    strikes = _amounts(payload, "strikes")
    premiums = _amounts(payload, "premiums")
    lot_size = payload.get("lot_size", 1)
    lots = payload.get("lots", 1)
    if any(type(x) is not int or not 1 <= x <= 1_000_000 for x in (lot_size, lots)):
        raise ValueError("Lot size and number of lots must be whole numbers from 1 to 1,000,000.")
    strategy = build_preset(name, strikes, premiums, lot_size=lot_size, lots=lots)
    summary = strategy.summary()
    roots = [price for interval in summary.break_evens for price in interval if price is not None]
    low = min(strikes)
    high = max(strikes)
    padding = max((high - low) * 0.45, high * 0.18, 1e-8)
    start = max(0.0, low - padding)
    end = high + padding
    # Always include all finite break-even points, regardless of where the strikes lie.
    if roots:
        start = min(start, max(0.0, min(roots) - padding * 0.25))
        end = max(end, max(roots) + padding * 0.25)
    spots = sorted({0.0, start, end, *strikes, *roots})
    return {
        "points": strategy.profile(spots),
        "start": start,
        "end": end,
        "minimum": summary.min_pnl if math.isfinite(summary.min_pnl) else None,
        "maximum": summary.max_pnl if math.isfinite(summary.max_pnl) else None,
        "break_evens": summary.break_evens,
    }


class ExplorerHandler(BaseHTTPRequestHandler):
    def _send(self, status, body, mime_type):
        self.send_response(status)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, value):
        self._send(status, json.dumps(value, allow_nan=False).encode(), "application/json; charset=utf-8")

    def _trusted_host(self):
        port = self.server.server_port
        good = self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")
        if not good:
            self._json(403, {"error": "Open the explorer using its printed local URL."})
        return good

    def do_GET(self):
        if not self._trusted_host():
            return
        if self.path == "/api/presets":
            self._json(200, preset_data())
        elif self.path in PAGES:
            name, mime = PAGES[self.path]
            self._send(200, (ASSETS / name).read_bytes(), mime)
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self):
        if not self._trusted_host():
            return
        if self.path != "/api/payoff":
            self._json(404, {"error": "Not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self._json(415, {"error": "Expected application/json."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if not 0 < length <= 4096:
            self._json(400, {"error": "Request must contain at most 4 KB of JSON."})
            return
        try:
            result = payoff_data(json.loads(self.rfile.read(length)))
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            self._json(400, {"error": "Invalid JSON."})
            return
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
            return
        self._json(200, result)

    def log_message(self, format, *args):
        # Calculator calls need no access log.
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="local port (default: 8765; use 0 for any available port)")
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error("--port must be between 0 and 65535")
    with ThreadingHTTPServer(("127.0.0.1", args.port), ExplorerHandler) as server:
        print(f"Open http://127.0.0.1:{server.server_port} in a browser. Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
