# QuantForge

**Replay trading rules on historical candles and inspect each fill.** A small offline Python toolkit for testing strategy assumptions, with a standalone HTML report and CSV trade log.

Python 3.10+ · Standard library only · MIT · v0.1.0

## Run the demo

Download and extract the repository. Open a terminal in the folder containing this README and run the following command. On Windows you can replace `python` with `py`.

```sh
python -m quantforge examples/synthetic.csv --fee 0.5 --slip 0.1 --multiplier 10 --audit
```

Open **report/index.html** in a browser. Move over the chart to inspect a bar, switch between equity and drawdown, or filter the trade log by direction. Open **report/trades.csv** for individual fills. Each run replaces these files unless you choose another folder with `--out`.

The included 360 synthetic one-minute bars produce 11 trades and net P&L of 1,982.40 in arbitrary currency units with these settings. This is a reproducibility check on invented data. It provides no evidence of future returns.

## Use your own data

Provide a CSV with ISO timestamps in strictly increasing order, one consistent timezone and complete, evenly spaced candles. Timestamps label bars. The loader checks order and price ranges but does not detect missing sessions or normalize time zones.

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

Groups start at row one and can cross session boundaries. Align and split sessions before grouping when needed. The higher-timeframe signal updates only after a full group closes. EMA uses the first close as its seed and waits for the slow window before trading.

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

Run `python -m unittest discover -s tests -v` from the repository root. For a fill discrepancy, include a small synthetic CSV, signal sequence and expected fills. Please keep private trading records, credentials and proprietary strategies out of issues and pull requests.

Released under the [MIT License](LICENSE).
