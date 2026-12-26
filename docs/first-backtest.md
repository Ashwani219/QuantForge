# Your first Quantora backtest

**Goal:** Run an EMA crossover with an ADX filter on 360 synthetic one-minute candles and see whether your result matches the reference. You need Python 3.10 or newer, a browser, and a terminal. No package installation, market-data account, or broker login is needed.

## 1. Start the dashboard

[Download Quantora's main branch](https://github.com/Ashwani219/Quantora/archive/refs/heads/main.zip), extract it, and open a terminal in the folder that contains `README.md`. On Windows, you can open that folder in File Explorer, type `powershell` in the address bar, and press Enter.

```sh
python -m quantforge.dashboard
```

On Windows, if `python` isn't recognized, try `py -m quantforge.dashboard`. Open [127.0.0.1:8766](http://127.0.0.1:8766) in your browser and leave the terminal open. If the port is occupied, add `--port 8767` to the command and use the address it prints. Press **Ctrl+C** in the terminal when you are done.

## 2. Run the sample

1. Click **Load synthetic sample**. This uses [examples/synthetic.csv](../examples/synthetic.csv); no upload is needed.
2. Under **Preset**, select **EMA crossover + ADX**.
3. Keep **fast EMA 9**, **slow EMA 21**, **ADX period 14**, and **ADX must exceed 22**. Keep **bars per signal candle 1**, **capital 100,000**, **lots 1**, and **contract multiplier 1**. Leave fee and slippage at zero and leave stop and target blank.
4. Click **Run backtest**.

## 3. Compare your result

| Expected with the settings above | Value |
| --- | ---: |
| Candles tested | 360 |
| Closed trades | 7 |
| Net P&L | 133.43 |
| Maximum drawdown | 0.03% |

These numbers are a software check on invented data, not actual returns. The crossover is checked at candle close, ADX must be strictly above the threshold on that candle, and a signal order fills at the next available open. Try setting **ADX must exceed** to **100** and running again: the model should report **zero trades**, because ADX cannot exceed 100.

## Tell us how it went

[Share first-run feedback](https://github.com/Ashwani219/Quantora/issues/new?template=first_run.yml). A short note is enough: did you match the reference, where did you get stuck, and what one change would help? It is useful to hear from you even if everything worked. Please use only the bundled sample and don't post client or account data.
