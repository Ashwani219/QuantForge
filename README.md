# Quantora

*Research. Simulate. Refine.*

**Backtest candle-based strategies and model options payoffs.** Quantora is an offline Python toolkit with a standalone HTML report, CSV trade log, and multi-leg options payoff builder.

[![Tests](https://github.com/Ashwani219/Quantora/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Ashwani219/Quantora/actions/workflows/tests.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#run-the-demo)
[![License MIT](https://img.shields.io/badge/License-MIT-168364)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/Ashwani219/Quantora?color=6554C0)](https://github.com/Ashwani219/Quantora/releases/latest)

Quantora uses only the Python standard library. The package name remains `quantforge` so existing scripts and commands keep working.

**New here?** [Run your first backtest in five minutes](docs/first-backtest.md) using the bundled sample and a no-code preset. [Share first-run feedback](https://github.com/Ashwani219/Quantora/issues/new?template=first_run.yml) whether it worked or not.


For Indian market CSVs, see the [NSE/MCX dashboard quickstart](docs/indian-market-data.md) and its reproducible synthetic example.

## Quick demo: Bull call spread

Download and extract the repository. From its root, run the options example with Python 3.10 or later (on Windows, `py` also works):

```sh
python -m examples.options
```

The example includes a long straddle and a bull call spread. The spread buys the 100 call for 8 and sells the 120 call for 3, for a net cost of 5 per unit.

![Bull call spread expiry payoff: loss capped at 5, break-even at 105, profit capped at 15.](docs/images/bull-call-spread.svg)

To build the same spread in Python:

```python
from quantforge import OptionLeg, OptionsStrategy

spread = OptionsStrategy([
    OptionLeg("call", "long", strike=100, premium=8),
    OptionLeg("call", "short", strike=120, premium=3),
])
print(spread.profile([90, 105, 110, 130]))  # (spot at expiry, total P&L)
print(spread.summary())  # min P&L -5, max P&L 15, break-even 105
```

Use `"call"` or `"put"`, `"long"` or `"short"`, a positive strike, a nonnegative premium per unit, and a positive integer `quantity` per leg (default 1). The optional strategy `multiplier` applies to all legs (default 1). Each break-even pair is an inclusive zero-P&L interval: `(105, 105)` is one point and `(100, None)` extends upward without limit. Infinite P&L bounds are reported as `inf` or `-inf`.

All legs must be on one underlying and share one expiration. This is a static payoff model on nonnegative underlying prices. It includes entry premiums but not fees, margin, early assignment, liquidity, or execution. It does not place orders or predict profit.

## Interactive options payoff explorer

From the repository root, start the local calculator with Python 3.10 or newer:

```sh
python -m quantforge.options_explorer
```

Open **http://127.0.0.1:8765**. If the port is in use, run the same command with `--port 8766` and open the address it prints. Press **Ctrl+C** in the terminal to stop. The server listens only on this computer and uses no external packages, market data or broker login.

1. Pick a preset. Its sample strikes and premiums are synthetic.
2. Enter your own strikes and premiums per unit, plus **units per lot** and **number of lots**. Click **Update payoff**.
3. Read maximum profit, maximum loss and the break-even prices or intervals. On the chart, teal marks profit, pink marks loss, and gold marks break-even. Hover or use the keyboard slider to inspect a price. Select **Include spot price zero** to see the full downside.

| Preset | Legs at one expiry |
| --- | --- |
| Bull call spread | Long lower-strike call; short higher-strike call |
| Bear put spread | Short lower-strike put; long higher-strike put |
| Long straddle | Long call and long put at the same strike |
| Long strangle | Long lower-strike put and long higher-strike call |
| Iron condor | Long low put, short inner put, short inner call, long high call |
| Iron butterfly | Long lower put and higher call; short put and call at the middle strike |

**Example:** Buy the 100 call at 8 and sell the 120 call at 3. With 50 units per lot and two lots, the maximum loss is **500**, maximum profit **1,500**, and break-even **105**. Changing position size scales P&L, not the break-even price. For a long straddle at strike 100 with both premiums set to 5, profit is unlimited to the upside, both break-evens are 90 and 110, and maximum loss is 10 per unit.

The same presets are available in Python:

```python
from quantforge.options_presets import build_preset

spread = build_preset(
    "bull_call_spread", strikes=[100, 120], premiums=[8, 3],
    lot_size=50, lots=2,
)
print(spread.payoff(105))  # 0.0
print(spread.summary())   # min_pnl=-500, max_pnl=1500, break_evens=((105, 105),)
```

[Payoff preset tests](tests/test_options_presets.py) · [Explorer tests](tests/test_options_explorer.py). The chart shows expiry P&L, not an option price or a forecast.

## Run the demo

Download and extract the repository. Open a terminal in the folder containing this README and run the following command. On Windows you can replace `python` with `py`.

```sh
python -m quantforge examples/synthetic.csv --fee 0.5 --slip 0.1 --multiplier 10 --audit
```

Open **report/index.html** in a browser. Move over the chart to inspect a bar, switch between equity and drawdown, or filter the trade log by direction. Open **report/trades.csv** for individual fills. Each run replaces these files unless you choose another folder with `--out`.

The included 360 synthetic one-minute bars produce 11 trades and net P&L of 1,982.40 in arbitrary currency units with these settings. This is a reproducibility check on invented data. It provides no evidence of future returns.

## Trading dashboard

Use the browser instead of writing a strategy script. From the repository root, run:

```sh
python -m quantforge.dashboard
```

On Windows, `py -m quantforge.dashboard` also works. Open **http://127.0.0.1:8766**. If the port is occupied, add `--port 8767` and use the address printed in the terminal. Press **Ctrl+C** to stop. The dashboard runs locally with Python 3.10+ and the standard library. It doesn't upload market data to an external service or place orders.

1. Load the synthetic sample or select a CSV with `time,open,high,low,close` columns. The preview accepts up to 20,000 candles within a 2 MiB request.
2. Choose **EMA trend** or **EMA crossover + ADX**, then set the EMA periods, timeframe factor, and position size. Commission per lot per side and slippage in price points default to zero; set them for a more realistic simulation. Stop and target are optional fixed distances in price points.
3. Run the backtest to see candles, simulated fills, net P&L, maximum drawdown and individual trades.

The default rule is **EMA trend**. It starts after the slow EMA's warm-up, targets long when the fast EMA is above the slow EMA, short when below it, and flat when the two are equal. It reads completed groups, then fills at the next source candle's open. The chart shows the source candles even if the signal uses a higher timeframe. For a five-minute signal on one-minute CSV data, select factor 5. Grouping starts at the first row and restarts after timestamp gaps. The dashboard warns about detected gaps and insufficient EMA warm-up.

[Desktop dashboard](https://github.com/Ashwani219/Quantora/releases/download/v0.4.0/desktop.png) · [Mobile dashboard](https://github.com/Ashwani219/Quantora/releases/download/v0.4.0/mobile.png)

**Reproduce the sample:** use fast 9, slow 21, factor 1, one lot, multiplier 10, capital 100,000, fee 0.5 per lot per side, slippage 0.1, and leave stop and target blank. On the synthetic sample this produces **11 trades**, **1,982.40 net P&L** and **0.40% maximum drawdown**, matching the Python CLI below. These are invented data, not evidence of performance.

```sh
python -m quantforge examples/synthetic.csv --fast 9 --slow 21 --factor 1 --multiplier 10 --fee 0.5 --slip 0.1 --audit
```

**No-code example: EMA 9/21 crossover + ADX > 22.** Select the **EMA crossover + ADX** preset, leave ADX period at 14, and use factor 1 if the CSV is already at your desired timeframe. On a closed signal candle, a fast EMA cross above/below the slow EMA enters long/short only when ADX is **strictly greater** than 22. An opposite cross closes the old side even without ADX confirmation; if confirmed it also reverses. A later ADX rise alone is not an entry. Orders fill at the next source open. A stop or target does not re-enter while the same position signal remains latched. The optional preset is available in the dashboard and as `quantforge.ema_crossover_adx`; the report CLI still defaults to EMA trend.

See the [dashboard guide](docs/dashboard.md) for filters, exit timing, analytics and downloads.

## Use your own data

Provide a CSV with ISO timestamps in strictly increasing order, one consistent timezone and complete, evenly spaced candles. UTC timestamps may end in `Z` or `+00:00`. Timestamps label bars. The loader checks order and price ranges but does not normalize time zones. For grouping, the first two rows must be consecutive because their timestamp difference sets the source candle interval.

```csv
time,open,high,low,close
2026-01-01T09:15:00,100,104,99,103
2026-01-01T09:16:00,103,105,100,101
```

For five-minute signals on one-minute data use the following command.

```sh
python -m quantforge examples/synthetic.csv --factor 5 --fast 3 --slow 9 --stop 12 --target 24 --out report/five
python -m quantforge --help
```

Groups start at row one and restart after a gap longer than the source candle interval. Incomplete groups are discarded. This is not an exchange calendar: the first row of each run anchors its groups, so use data that starts at the desired boundary. The higher-timeframe signal updates only after a full group closes; EMA history and the next-open execution rules are unchanged across gaps. EMA uses the first close as its seed and waits for the slow window before trading.

## Indicator strategies in v0.2.0

Run all four examples from the repository root with Python 3.10 or newer.

```sh
python -m examples.strategies
```

[Strategy source](examples/strategies.py) · [Indicator tests](tests/test_advanced.py)

| Function | Entry and exit rules |
| --- | --- |
| `trend_filter(bars)` | Follow SuperTrend while ADX is at least 25, otherwise stay flat. |
| `breakout(bars)` | Trade a close beyond the previous Donchian channel with SAR confirmation. Exit on a SAR breach or reverse on an opposite breakout. |
| `reversion(bars)` | Enter outside a Bollinger band with raw StochRSI at 20 or below, or 80 or above. Exit at the mean or reverse on an opposite setup. |
| `momentum(bars, volumes)` | After 26 bars, trade when MACD histogram and price relative to daily VWAP agree. Otherwise stay flat. |

The examples use synthetic prices and the fourth uses invented volume weights. They check the first 60 prefixes for signal changes and print summaries for all 360 bars. The report CLI still runs the EMA strategy. To run an example on another file, replace the path in this snippet.

```python
from quantforge import load, backtest
from examples.strategies import breakout

bars = load("examples/synthetic.csv")
result = backtest(bars, breakout(bars), fee=0.5, slip=0.1)
print(len(result["trades"]), result["net"])
```

### Indicator reference

Import these functions directly from `quantforge`. Each output list aligns with the input. Check for `None` before using a value. Use a list of closing prices for `values` and a list of Bar objects for `bars`.

| Call with defaults | Output and conventions |
| --- | --- |
| `supertrend(bars, 10, 3.0)` | Band and direction lists. Starts bearish at the first ATR, then returns +1 for bullish and −1 for bearish. |
| `adx(bars, 14)` | Wilder-smoothed trend strength. First value at bar 28, counting from 1. Flat movement gives zero. |
| `macd(values, 12, 26, 9)` | Line, signal and histogram. EMAs start at the first observation, so early values can differ from other platforms. |
| `vwap(bars, volumes, sessions=None)` | Volume-weighted average of (high + low + close) / 3. Cumulative unless session keys change. Undefined until positive volume. |
| `bollinger_bands(values, 20, 2.0)` | Upper, mean, lower. Uses population standard deviation. |
| `stochastic_rsi(values, 14, 14)` | Raw unsmoothed 0–100 oscillator. A flat RSI range gives 50. |
| `donchian_channel(bars, 20)` | Upper, midpoint, lower including the current candle. Compare the current close with the prior channel for breakouts. |
| `parabolic_sar(bars, 0.02, 0.2)` | SAR starts on the second bar using the first two closes for direction. Clamps to the prior two bars and reverses on touch. |

For VWAP, supply one nonnegative volume per bar in the same order. The OHLC loader ignores extra CSV columns. To read a CSV with a volume column, use the following alongside `load`.

```python
import csv
from quantforge import load, vwap

path = "your_data.csv"
bars = load(path)
with open(path, newline="", encoding="utf-8-sig") as source:
    volumes = [float(row["volume"]) for row in csv.DictReader(source)]
daily = vwap(bars, volumes, sessions=[bar.time.date() for bar in bars])
```

Calendar dates follow the input timezone. For overnight markets supply exchange-session keys instead.

## Write a strategy

Return a desired position for each completed candle. Use 1 for long, 0 for flat and -1 for short. Save this example next to the README and run it with Python.

```python
from quantforge import audit, backtest, contracts, load, rsi

bars = load("examples/synthetic.csv")

def strategy(rows):
    values = rsi([row.close for row in rows], 14)
    return [int(v is not None and v < 30) for v in values]

assert audit(bars, strategy) is None
lots = contracts(budget=500, stop=10, multiplier=10, fee=1, slip=0.1)
if lots:
    result = backtest(bars, strategy(bars), lots=lots, multiplier=10,
                      fee=1, slip=0.1, stop=10)
    print(result["net"], result["trades"][:2])
```

The audit recomputes every shorter prefix and reports the first length that disagrees with the full run. It can be slow on large inputs. It cannot detect future information already present in an input column or external data.

## Execution model

- Orders fill on the following open. An opposite state reverses at that open. The last signal has no next bar. Remaining positions close at the final close.
- Signals take priority at the open. A carried position that gaps through a stop or target exits at the open. If both levels are touched intrabar, the stop wins. A persistent signal can re-enter on the next bar.
- Stops, targets and adverse slippage use price points. Fees apply per lot on each side. For fixed futures contracts, set multiplier to the currency value per point per lot. Equity includes open P&L and paid fees. Drawdown uses closing equity peaks.
- For a fixed options spread use `spread([(1, load("call_a.csv")), (-1, load("call_b.csv"))])` with synchronized premium series and a common multiplier. Signed ratios specify the legs of one long spread. Set costs for the combined spread. Only open and close are available for the synthetic spread, so omit intrabar stops and targets. Simulate each expiry separately.
- No live orders, margin checks, expiry handling, assignment, contract rolling or liquidity model. Position sizing estimates risk at the stop. Gaps can cause larger losses.

## Contribute

Read the [contribution guide](CONTRIBUTING.md) or [open an issue](https://github.com/Ashwani219/Quantora/issues/new/choose).

Run `python -m unittest discover -s tests -v` from the repository root. For a fill discrepancy, include a small synthetic CSV, signal sequence and expected fills. Please keep private trading records, credentials and proprietary strategies out of issues and pull requests.

Released under the [MIT License](LICENSE).
