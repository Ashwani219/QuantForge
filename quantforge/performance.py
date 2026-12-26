"""Close-marked account analytics for the local dashboard."""
from itertools import groupby
from math import sqrt
from statistics import fmean, stdev


def performance(result, bars, capital):
    pnl = [t["pnl"] for t in result["trades"]]
    wins = [p for p in pnl if p > 0]
    losses = [-p for p in pnl if p < 0]
    streak = {True: 0, False: 0}
    for sign, group in groupby(pnl, lambda p: (p > 0) - (p < 0)):
        if sign:
            streak[sign > 0] = max(streak[sign > 0], len(list(group)))
    closes = {}
    for bar, value in zip(bars, result["equity"]):
        closes[bar.time.date().isoformat()] = value
    daily, monthly, returns = {}, {}, []
    previous = month_start = capital
    for date, value in closes.items():
        if date[:7] not in monthly:
            month_start = previous
        monthly[date[:7]] = 100 * (value / month_start - 1) if month_start > 0 else None
        daily[date] = value - previous
        if previous > 0:
            returns.append((value - previous) / previous)
        previous = value
    sharpe = sortino = None
    if len(returns) == len(daily) and len(returns) >= 2:
        excess = fmean(returns) * sqrt(252)
        deviation = stdev(returns)
        downside = sqrt(fmean(min(r, 0)**2 for r in returns))
        sharpe = excess / deviation if deviation else None
        sortino = excess / downside if downside else None
    metrics = {
        "Win rate (%)": 100 * len(wins) / len(pnl) if pnl else None,
        "Profit factor": sum(wins) / sum(losses) if losses else None,
        "Expectancy": fmean(pnl) if pnl else None,
        "Sharpe": sharpe, "Sortino": sortino,
        "Avg reward / risk": fmean(wins) / fmean(losses) if wins and losses else None,
        "Longest win streak": streak[True], "Longest loss streak": streak[False],
    }
    return dict(metrics=metrics, daily=daily, monthly=monthly)
