# Backtest Lab · v0.4.0

Run `python -m quantforge.dashboard` from the project folder. Open the printed loopback URL. Try **Load synthetic sample → EMA crossover + ADX → Run backtest**. Unchanged settings produce seven trades. With ADX threshold 100, expect zero. The sample covers one day, so annualized metrics are unavailable.

## Strategy timing

Use EMA trend for a persistent target position or EMA crossover + ADX for event-based entries. Add RSI(14) above 50 for longs or below 50 for shorts, MACD(12,26,9) histogram above/below zero after 26 groups, or both. Trend confirms each completed group. Crossover checks only at a position change and never enters late on a missed cross. Unconfirmed opposite signals exit. EMA overlays hold the latest completed group value. Source candles remain visible. Select 30/60/120/240 bars to zoom and move the pointer to inspect OHLC.

Orders execute at the following open before protection. Set trailing distance and breakeven trigger in points. A trail starts at entry minus the distance for longs (plus for shorts). After each candle, its favorable extreme tightens the next candle's stop. Reaching the trigger moves protection to entry before costs. Tightest protection wins. Gaps fill at open. Stop beats target on ambiguous candles. A fixed stop or target can trigger on the entry candle. Trend may re-enter, crossover waits for a new state.

## Read the results

All P&L uses account currency after simulated fees and slip. Expectancy averages closed trades, win rate divides positive trades by all trades, profit factor divides gross gains by absolute gross losses, and realized reward/risk divides average win by average absolute loss. Flat trades reset both streaks. Undefined ratios show a dash.

Daily P&L is the change in close-marked equity since the previous observed date, starting at initial capital. Monthly return divides the last equity by the previous month's ending equity and subtracts one. Missing dates are skipped, using input calendar dates. Drawdown chart is percent below peak. Sharpe and Sortino use arithmetic daily returns, zero benchmark and square-root-of-252 annualization. Denominators are sample standard deviation and root mean square of negative parts over all dates respectively. Fewer than two dates, nonpositive starting equity for a return, or zero denominators disable ratios. Adjust interpretation for partial days and non-exchange calendars.

## Files and verification

Save settings downloads version 1 JSON without prices. Loading restores inputs only. Run again to apply. Select a trade to jump to its exit. CSV and Excel XML include all trades. Open the XML workbook in desktop Excel. Print → Save as PDF captures the current dashboard view and up to 500 recent trades. No files leave the device.

Run `python -m unittest discover -s tests`. The optional browser suite needs Google Chrome and Playwright. Run `python tests/browser_check.py` to capture desktop and mobile screenshots under screens/. The [browser runs](https://github.com/Ashwani219/Quantora/actions/workflows/dashboard.yml) attach these as dashboard-screens.
