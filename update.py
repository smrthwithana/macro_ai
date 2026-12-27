"""Refresh Macro AI: download prices, train, score, write web/data.js.

    python update.py          live data from Yahoo Finance
    python update.py --demo   simulated prices, to preview the app offline
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

import data
import model
from stocks import STOCKS

OUT = Path(__file__).parent / "web" / "data.js"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="use simulated prices")
    args = ap.parse_args()

    if args.demo:
        prices, problems = data.demo_prices(STOCKS), []
    else:
        print("Downloading prices...")
        prices, problems = data.live_prices(STOCKS)
    for p in problems:
        print("  skipped:", p)
    if len(prices) < 5:
        sys.exit("Fewer than 5 stocks downloaded. Check your internet connection and try again.")

    print("Training and testing models (about a minute)...")
    try:
        results, report = model.run(prices)
    except ValueError as e:
        sys.exit(f"Cannot build the model: {e}")

    as_of = max(df.index[-1] for df in prices.values())
    stocks_out = []
    for name, symbol in STOCKS:
        df = prices.get(name)
        if df is None:
            stocks_out.append({"name": name, "symbol": symbol, "status": "no_data"})
            continue
        c = df["Close"]
        item = {
            "name": name, "symbol": symbol, "days": int(len(c)),
            "price": round(float(c.iloc[-1]), 2),
            "chg1d": round(float(c.iloc[-1] / c.iloc[-2] - 1) * 100, 2) if len(c) > 1 else None,
            "chg5d": round(float(c.iloc[-1] / c.iloc[-6] - 1) * 100, 2) if len(c) > 5 else None,
            "series": [[str(i.date()), round(float(v), 2)] for i, v in c.tail(90).items()],
        }
        res = results.get(name)
        if res:
            item.update(status="scored", score=round(res["prob_up"] * 100),
                        signal=res["signal"], why=res["why"])
        else:
            item.update(status="too_new", need=model.MIN_DAYS)
        stocks_out.append(item)

    payload = {
        "meta": {
            "source": "demo" if args.demo else "live",
            "as_of": str(as_of.date()),
            "valid_until": str((as_of + pd.offsets.BDay(model.HORIZON)).date()),
            "horizon": model.HORIZON,
            "generated": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
        },
        "report": report,
        "stocks": stocks_out,
    }
    OUT.write_text("window.MACRO = " + json.dumps(payload) + ";\n")

    print(f"\nModel: {report['model']} | {report['verdict']}")
    for s in stocks_out:
        tag = f"{s['signal']:<4} score {s['score']}" if s["status"] == "scored" else s["status"]
        print(f"  {s['name']:<22} {tag}")
    print(f"\nDone. Open web/index.html in your browser.")


if __name__ == "__main__":
    main()
