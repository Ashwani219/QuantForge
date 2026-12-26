import argparse
import csv
import json
from pathlib import Path
from . import audit, backtest, load, trend
from .indicators import _trend_details


def main():
    parser = argparse.ArgumentParser(description="Quantora EMA research report")
    parser.add_argument("csv")
    for key, default in dict(fast=9, slow=21, factor=1, lots=1).items():
        parser.add_argument("--" + key, type=int, default=default)
    for key, default in dict(capital=100000, fee=0, slip=0, multiplier=1,
                             stop=None, target=None).items():
        parser.add_argument("--" + key, type=float, default=default)
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--out", default="report")
    args = parser.parse_args()
    bars = load(args.csv)

    def strategy(rows):
        return trend(rows, args.fast, args.slow, args.factor)

    try:
        signals, warnings = _trend_details(bars, args.fast, args.slow, args.factor)
    except ValueError as error:
        parser.error(str(error))
    for warning in warnings:
        print("Warning:", warning)
    if args.audit:
        print("First inconsistent prefix (None means stable):", audit(bars, strategy))
    result = backtest(bars, signals, args.capital, args.lots, args.multiplier,
                      args.fee, args.slip, args.stop, args.target)
    dates = [b.time.isoformat() for b in bars]
    out = Path(args.out)
    out.mkdir(exist_ok=True, parents=True)
    with (out / "trades.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f)
        writer.writerow(["entry_bar", "exit_bar", "side", "entry", "exit", "pnl", "reason"])
        for t in result["trades"]:
            writer.writerow([dates[t["start"]], dates[t["end"]], t["side"],
                             t["entry"], t["exit"], t["pnl"], t["reason"]])
    data = dict(result, dates=dates, capital=args.capital, fast=args.fast,
                slow=args.slow, factor=args.factor, fee=args.fee, slip=args.slip)
    template = Path(__file__).with_name("report.html").read_text(encoding="utf8")
    (out / "index.html").write_text(template.replace("__RESULT__", json.dumps(
        data, allow_nan=False)), encoding="utf8")
    print(f"{len(result['trades'])} trades | Net {result['net']:.2f} | "
          f"Max drawdown {result['drawdown']:.2f}% | {out / 'index.html'}")


if __name__ == "__main__":
    main()
