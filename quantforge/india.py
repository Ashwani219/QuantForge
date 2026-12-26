"""Import one Indian instrument at a time and model its historical sessions."""
import csv
import io
import re
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from math import isfinite

from .engine import Bar, _parse_time

IST = timezone(timedelta(hours=5, minutes=30), "IST")
INSTRUMENTS = {
    "NSE": ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY"),
    "MCX": ("GOLD", "GOLDM", "GOLDGUINEA", "SILVER", "SILVERM", "NATURALGAS", "CRUDEOIL"),
}
ALIASES = {
    "timestamp": ("timestamp", "datetime", "dateandtime", "bartime", "ts"),
    "date": ("date", "tradedate", "tradingdate"),
    "time": ("time",),
    "open": ("open", "o", "openprice"),
    "high": ("high", "h", "highprice"),
    "low": ("low", "l", "lowprice"),
    "close": ("close", "c", "closeprice", "closingprice"),
    "volume": ("volume", "vol", "totaltradedquantity", "tottrdqty", "tradedvolume"),
    "interest": ("openinterest", "oi"),
    "symbol": ("symbol", "tradingsymbol", "ticker", "instrument"),
    "expiry": ("expiry", "expirydate", "expiration", "expirationdate"),
}
DAY = timedelta(days=1)


def _date(value, label):
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%Y/%m/%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%d%b%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except (TypeError, ValueError):
            continue
    raise ValueError(f"Invalid {label}; use YYYY-MM-DD")


def _clock(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{2}:\d{2}", value):
        raise ValueError("Session times must use HH:MM in IST")
    return time.fromisoformat(value)


def _source_offset(value):
    if value in ("IST", "UTC"):
        return IST if value == "IST" else timezone.utc
    if isinstance(value, str) and re.fullmatch(r"[+-](0[0-9]|1[0-4]):[0-5][0-9]", value):
        return _parse_time("2000-01-01T00:00" + value).tzinfo
    raise ValueError("Source timezone must be IST, UTC or a fixed offset such as +02:00")


def _timestamp(value, zone):
    if re.fullmatch(r"\d{10}|\d{13}", value):
        return datetime.fromtimestamp(int(value) / (1000 if len(value) == 13 else 1),
                                      timezone.utc).astimezone(IST)
    try:
        # A date by itself is not an intraday bar.
        if len(value) < 12:
            raise ValueError
        stamp = _parse_time(value)
    except ValueError:
        parts = value.split()
        if len(parts) != 2:
            raise ValueError("Expected a date and time, ISO timestamp, or Unix timestamp") from None
        stamp = datetime.combine(_date(parts[0], "candle date"), time.fromisoformat(parts[1]))
    return stamp.replace(tzinfo=stamp.tzinfo or zone).astimezone(IST)


def _positive(value, label, integer=False):
    if (type(value) not in (int, float) or (integer and type(value) is not int)
            or not isfinite(value) or value <= 0):
        raise ValueError(f"{label} must be a positive {'integer' if integer else 'number'}")
    return value


def _schedule(config, exchange):
    templates = {"NSE": ["09:15", "15:30"], "MCX": ["09:00", "23:30"]}
    cfg = config.get("session", templates[exchange])
    if not isinstance(cfg, list) or len(cfg) != 2:
        raise ValueError("Session must contain open and close")
    begin, end = map(_clock, cfg)
    if begin >= end:
        raise ValueError("Session must open before close on the same date")
    overrides = config.get("calendar", {})
    if not isinstance(overrides, dict):
        raise ValueError("Calendar must be an object keyed by IST date")
    sessions = {}
    for key, pair in overrides.items():
        day = _date(key, "calendar date")
        if pair is None:
            sessions[day] = None
        elif isinstance(pair, list) and len(pair) == 2:
            start, stop = map(_clock, pair)
            if start >= stop:
                raise ValueError("Calendar session must open before close")
            sessions[day] = start, stop
        else:
            raise ValueError("Calendar values must be null (closed) or [open, close]")

    def session(day):
        return sessions.get(day, (begin, end) if day.weekday() < 5 else None)
    return session


def prepare(text, config):
    """Return normalized bars, preview information, and execution controls.

    All bars use opening timestamps. No automatic contract rolls or price repair.
    """
    keys = {"exchange", "instrument", "timezone", "day_mode", "session", "calendar",
            "entry_start", "entry_end", "square_off", "expiry", "contracts", "minutes"}
    if not isinstance(config, dict) or config.keys() - keys:
        raise ValueError("Invalid Indian market settings")
    exchange = config.get("exchange")
    instrument = config.get("instrument")
    if not isinstance(exchange, str) or exchange not in INSTRUMENTS:
        raise ValueError("Select NSE or MCX")
    if not isinstance(instrument, str) or not instrument.strip() or len(instrument) > 80:
        raise ValueError("Supply an instrument name")
    instrument = instrument.strip().upper()
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Supply nonempty CSV text")
    zone = _source_offset(config.get("timezone", "IST"))
    mode = config.get("day_mode", "intraday")
    if mode not in ("intraday", "positional"):
        raise ValueError("Select intraday or positional mode")
    session = _schedule(config, exchange)
    start, end, cutoff = [(_clock(config[k]) if config.get(k) else None)
                          for k in ("entry_start", "entry_end", "square_off")]
    if start and end and start >= end:
        raise ValueError("Entry window must open before it closes")
    if cutoff and start and cutoff <= start:
        raise ValueError("Square-off must be after the entry start")
    expiry = _date(config["expiry"], "expiry") if config.get("expiry") else None
    source = text.lstrip("\ufeff")
    first = source.splitlines()[0]
    delimiter = max((",", "\t", ";"), key=first.count)
    reader = csv.DictReader(io.StringIO(source), delimiter=delimiter, strict=True)
    fields = reader.fieldnames or []
    normalized = [re.sub(r"[^a-z0-9]", "", x.casefold()) for x in fields]
    if len(set(normalized)) != len(fields):
        raise ValueError("CSV has duplicate column names")
    mapped = {k: next((fields[normalized.index(x)] for x in names if x in normalized), None)
              for k, names in ALIASES.items()}
    if not all(mapped[k] for k in ("open", "high", "low", "close")) or not (
            mapped["timestamp"] or mapped["time"]):
        raise ValueError("CSV needs a timestamp (or date + time) and open, high, low, close")
    rows, bars, warnings = [], [], []
    symbols, expiries, seen = set(), set(), set()
    for row in reader:
        def cell(k):
            return (row.get(mapped[k]) or "").strip()
        try:
            stamp = cell("timestamp") or " ".join(filter(None, (cell("date"), cell("time"))))
            t = _timestamp(stamp, zone)
            if t in seen:
                raise ValueError("duplicate timestamp after timezone normalization")
            seen.add(t)
            if bars and t < bars[-1].time:
                raise ValueError("timestamps are out of order")
            prices = [float(cell(k)) for k in ("open", "high", "low", "close")]
            if min(prices) <= 0:
                raise ValueError("OHLC prices must be positive")
            b = Bar(t, *prices)
            optional = [float(cell(k)) if cell(k) else None for k in ("volume", "interest")]
            if any(v is not None and (not isfinite(v) or v < 0) for v in optional):
                raise ValueError("volume and open interest must be finite and nonnegative")
            symbol = cell("symbol").upper() or None
            expiration = _date(cell("expiry"), "CSV expiry") if cell("expiry") else None
            if symbol:
                symbols.add(symbol)
            if expiration:
                expiries.add(expiration)
        except (ValueError, OSError, OverflowError) as exc:
            raise ValueError(f"CSV line {reader.line_num}: {exc}") from None
        bars.append(b)
        rows.append(dict(time=t.isoformat(), open=b.open, high=b.high, low=b.low, close=b.close,
                         volume=optional[0], open_interest=optional[1], symbol=symbol,
                         expiry=expiration.isoformat() if expiration else None))
    if not bars:
        raise ValueError("No candle rows found")
    if len(bars) > 20_000:
        raise ValueError("CSV can contain at most 20,000 candles")
    if len(symbols) > 1 or len(expiries) > 1:
        raise ValueError("Upload one symbol and one futures expiry per backtest; rolls are not simulated")
    if expiry and expiries and expiry not in expiries:
        raise ValueError("Configured expiry differs from the CSV expiry")
    expiry = expiry or next(iter(expiries), None)
    if expiry and bars[-1].time.date() > expiry:
        raise ValueError("CSV contains bars after futures expiry")
    if symbols and instrument not in symbols:
        warnings.append(f"CSV symbol: {next(iter(symbols))}; selected instrument: {instrument}. Verify the mapping.")
    for key in ("volume", "open_interest"):
        missing = sum(r[key] is None for r in rows)
        if missing:
            warnings.append(f"Missing {key.replace('_', ' ')} on {missing} candle(s).")
    if not config.get("calendar"):
        warnings.append("No holiday calendar supplied; weekdays use the configured session.")
    if exchange == "MCX" and "session" not in config:
        warnings.append("MCX template uses 23:30 IST. Adjust for your date range and add calendar overrides.")
    groups = {}
    for i, b in enumerate(bars):
        day = b.time.date()
        hours = session(day)
        if hours is None or not hours[0] <= b.time.time() < hours[1]:
            raise ValueError(f"{b.time.isoformat()} is outside the configured trading session")
        groups.setdefault(day, []).append(i)
    gaps = Counter((b.time - a.time).total_seconds() for a, b in zip(bars, bars[1:])
                   if a.time.date() == b.time.date())
    minutes = config.get("minutes")
    if minutes is not None and (type(minutes) is not int or not 1 <= minutes <= 720):
        raise ValueError("Candle interval must be 1–720 minutes")
    seconds = minutes * 60 if minutes else min(gaps, key=lambda n: (-gaps[n], n)) if gaps else None
    if seconds is not None and not 0 < seconds <= 43200:
        raise ValueError("Could not infer an intraday timeframe; supply a candle interval")
    first_day, last_day = bars[0].time.date(), bars[-1].time.date()
    if (last_day - first_day).days > 36600:
        raise ValueError("Date range exceeds 100 years")
    missing, irregular = 0, 0
    allow, exits, bad_cutoffs = [False] * len(bars), {}, []
    step = timedelta(seconds=seconds) if seconds else None
    def at(day, value):
        return datetime.combine(day, value, IST)
    day = first_day
    while day <= last_day:
        hours = session(day)
        indices = groups.get(day, [])
        if hours:
            market_open, market_close = (at(day, t) for t in hours)
            if step:
                if indices:
                    times = [bars[i].time for i in indices]
                    left = times[0] if day == first_day else market_open
                    right = times[-1] + step if day == last_day else market_close
                    missing += max(0, (times[0] - left) // step)
                    missing += max(0, (right - times[-1] - timedelta(microseconds=1)) // step)
                    for a, b in zip(times, times[1:]):
                        missing += max(0, (b - a - timedelta(microseconds=1)) // step)
                        irregular += bool((b - a) % step)
                else:
                    missing += int((market_close - market_open - timedelta(microseconds=1)) // step + 1)
            forced = (min(at(day, cutoff), market_close) if cutoff else market_close)
            close_time = forced if mode == "intraday" else market_close if day == expiry else None
            for j, i in enumerate(indices):
                timestamp = bars[i].time
                allow[i] = ((j > 0 or mode == "positional")
                            and (not start or timestamp >= at(day, start))
                            and (not end or timestamp < at(day, end))
                            and (close_time is None or bool(step and timestamp + step <= close_time)))
            if close_time is not None and indices:
                # Require a candle close exactly at the scheduled instant. Never
                # pretend a stale price was a square-off fill across a data gap.
                boundary = next((i for i in indices if step and bars[i].time + step == close_time), None)
                if boundary is not None:
                    exits[boundary] = "expiry" if day == expiry else "square-off"
                elif day < last_day or day == expiry or (step and bars[indices[-1]].time + step >= close_time):
                    bad_cutoffs.append(f"{day} {close_time:%H:%M}")
        elif day == expiry:
            raise ValueError("Expiry falls on a closed date; supply the actual expiry and session")
        day += DAY
    if expiry and first_day <= expiry <= last_day and not groups.get(expiry):
        bad_cutoffs.append(f"{expiry} expiry")
    if irregular:
        warnings.append(f"{irregular} within-session intervals are not multiples of the detected timeframe.")
    if missing:
        warnings.append(f"{missing} expected candles missing from the configured sessions.")
    if not step:
        warnings.append("Could not infer candle interval. Enter the CSV timeframe in minutes.")
    if bad_cutoffs:
        warnings.append(f"Missing square-off/expiry candle at {bad_cutoffs[0]} IST ({len(bad_cutoffs)} affected session(s)).")
    specifications = config.get("contracts", [])
    if not isinstance(specifications, list):
        raise ValueError("Contract history must be a JSON list")
    rules = []
    for spec in specifications:
        if not isinstance(spec, dict) or spec.keys() != {"effective", "lot_size", "tick_size", "multiplier"}:
            raise ValueError("Each contract entry needs effective, lot_size, tick_size and multiplier")
        effective = _date(spec["effective"], "contract effective date")
        units = _positive(spec["lot_size"], "Lot size", integer=True) * _positive(spec["multiplier"], "Multiplier")
        rules.append((effective, units, _positive(spec["tick_size"], "Tick size")))
    rules.sort()
    if len({rule[0] for rule in rules}) != len(rules):
        raise ValueError("Duplicate contract effective date")
    if rules and rules[0][0] > first_day:
        raise ValueError("Contract history must start on or before the first candle date")
    if not rules:
        warnings.append("No contract specs supplied: preview only. Enter effective date, lot size, tick size and multiplier to run.")
    cursor = 0
    terms = []
    for b in bars:
        while cursor + 1 < len(rules) and rules[cursor+1][0] <= b.time.date():
            cursor += 1
        if rules:
            terms.append(rules[cursor][1:])
    preview = dict(exchange=exchange, instrument=instrument, count=len(bars), first=bars[0].time.isoformat(),
                   last=bars[-1].time.isoformat(), timeframe_minutes=seconds / 60 if seconds else None,
                   missing=missing if step else None, warnings=warnings, first_rows=rows[:5], last_rows=rows[-5:])
    return bars, preview, dict(entry_allowed=allow, forced_exits=exits, contract_terms=terms,
                               interval=step, blocked=bool(bad_cutoffs or not terms or not step))
