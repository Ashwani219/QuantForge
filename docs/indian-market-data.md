# Indian market data (NSE and MCX)

Quantora's local dashboard can preview historical intraday CSVs and simulate a
single instrument or a single futures contract in INR. It does not download data,
connect to a broker, fetch live exchange calendars or roll futures automatically.

## Try the synthetic example

1. Run `python -m quantforge.dashboard` and open http://127.0.0.1:8766.
2. Upload [india_broker.csv](../examples/india_broker.csv). Select **NSE → NIFTY**.
3. Set the session to **09:15–09:20 IST** for this deliberately short example.
   Keep **Intraday**, set prices to **IST**, and leave the candle interval on Auto.
4. Enter spec effective date **2025-12-01**, units per lot **10**, tick size **0.5**,
   and INR per point per unit **2**. These are fictional test values, not NSE specifications.
5. Click **Preview CSV**. It should show five one-minute bars and zero missing.
6. Run **EMA trend** with EMA periods **2** and **3**, one lot, zero fees and slippage.
   The expected trade is long from **102** to **105**, squared off at the **09:20**
   close for a simulated **₹60** profit.

The instrument dropdown includes NIFTY, BANKNIFTY, FINNIFTY and MIDCPNIFTY for
NSE; GOLD, GOLDM, GOLDGUINEA, SILVER, SILVERM, NATURALGAS and CRUDEOIL for MCX.
Choose **Custom instrument** to label another series.

## CSV conventions

| Source | Example header / timestamp |
| --- | --- |
| TradingView | `time,open,high,low,close,Volume` with ISO timestamps or Unix seconds/milliseconds |
| MT5 | Tab-separated `<DATE>`, `<TIME>`, `<OPEN>`, `<HIGH>`, `<LOW>`, `<CLOSE>`, optional `<VOL>`; date such as `2026.01.05` |
| Broker | `Date,Time,Open,High,Low,Close,Volume,Open Interest,Symbol,Expiry Date`; dates such as `05/01/2026` (day first) |

Files may use commas, tabs or semicolons; this importer expects plain numeric
prices and **bar-opening timestamps**. Explicit offsets are honored; timestamps
without an offset use the input timezone (IST, UTC or a fixed offset). For MT5,
use the actual server offset in the export; split uploads if a server's offset
changed during the sample. Broker-specific aliases are supported when they map
to the fields above; unknown columns are ignored. Tick count is not treated as
exchange volume. Missing volume and OI are warnings. Invalid OHLC, duplicate
or unordered timestamps and out-of-session bars stop the import with an error.
Limit: 20,000 candles and a 2 MiB request body.

The preview shows the first and last five rows, the date range, detected interval
and gaps. If the interval was inferred incorrectly, enter it in minutes. Overnight
gaps, weekends and dates marked closed are not counted as missing. For the first
and last date, the preview does not assume the file covers the full session.

## Calendar and execution

The editable NSE starter template is **09:15–15:30 IST** and the MCX starter
template **09:00–23:30 IST**. They are starting points, not universal schedules.
Check the [NSE session rules](https://betanseapi.nseindia.com/static/market-data/market-timings)
and [MCX trading hours](https://www.mcxindia.com/faq/market-operations)
for your instrument and historical dates. MCX non-agricultural closes can
differ, and holidays can have evening-only sessions. Add the dates relevant
to your dataset, for example:

```json
{"2026-01-26": null, "2026-02-01": ["09:15", "15:30"]}
```

These example overrides illustrate the format, not an official calendar.
By default Saturdays and Sundays are closed. Overrides can close weekdays,
adjust session hours or open special weekend sessions. The first entry and
entry cutoff constrain new orders; a signal can still exit an existing trade.
Intraday positions are closed at the configured cutoff or session close,
whichever comes first, after intrabar protection. A completed historical
session missing its square-off bar blocks the run rather than inventing a fill.
The final day may end early; the usual end-of-test exit then applies.
Positional positions can carry overnight but cannot carry past supplied expiry;
if expiry is in the dataset, its final session candle must be available.
Expiry in the CSV is used when an explicit expiry is not entered.

## Contract history and P&L

For historical changes, enter dated rows under **Calendar overrides and
historical contract changes**. The following example uses synthetic values:

```json
[
  {"effective":"2025-12-01","lot_size":10,"tick_size":0.5,"multiplier":2},
  {"effective":"2026-01-06","lot_size":20,"tick_size":0.5,"multiplier":2}
]
```

Use either a row in the form or the JSON list for the same effective date,
not both. The earliest row must cover the start of the file. The active
specification at entry stays with that trade. Gross P&L is the signed change
in price points × lots × units per lot × INR per point per unit. Do not enter
the lot size again in the multiplier. Simulated fills are rounded adversely
to the applicable tick after applying slippage; fees are per lot per side.
Consult the historical exchange circular for contract units, price quotation
and expiry. Do not infer them from the name in the dropdown.
