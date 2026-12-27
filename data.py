"""Price data: live from Yahoo Finance, or simulated for a demo."""
import sys

import numpy as np
import pandas as pd


def live_prices(stocks, period="6y"):
    """Download daily prices. Returns ({name: DataFrame[Close, Volume]}, [problems])."""
    try:
        import yfinance as yf
    except ImportError:
        sys.exit("yfinance is missing. Run:  pip install -r requirements.txt")

    prices, problems = {}, []
    for name, symbol in stocks:
        df = None
        for _ in range(2):  # one retry
            try:
                df = yf.Ticker(symbol).history(period=period, auto_adjust=True)
                if len(df):
                    break
            except Exception:
                df = None
        if df is None or df.empty:
            problems.append(f"{name} ({symbol}): no data returned")
            continue
        df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
        df = df[["Close", "Volume"]].dropna(subset=["Close"])
        prices[name] = df[~df.index.duplicated()]
    return prices, problems


# Mirrors reality: these two listed recently, so their history is short.
DEMO_SHORT = {"Jio Platforms": 41, "NSE": 63}


def demo_prices(stocks, seed=7, planted=True, days=1500):
    """Simulated prices. NOT REAL. `planted=True` adds a weak momentum pattern
    so the demo shows a model finding something; False is a pure random walk
    (used by tests to prove the model does not fool itself)."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    market = rng.normal(0.0004, 0.009, days)
    prices = {}
    for name, _ in stocks:
        beta, vol = rng.uniform(0.6, 1.2), rng.uniform(0.008, 0.014)
        eps = rng.normal(0, vol, days)
        r = np.zeros(days)
        for t in range(days):
            memory = r[max(0, t - 5):t].mean() if (planted and t > 5) else 0.0
            r[t] = beta * market[t] + eps[t] + 0.25 * memory
        close = rng.uniform(300, 3000) * np.exp(np.cumsum(r))
        volume = rng.lognormal(15, 0.4, days)
        df = pd.DataFrame({"Close": close, "Volume": volume}, index=idx)
        prices[name] = df.iloc[-DEMO_SHORT[name]:] if name in DEMO_SHORT else df
    return prices
