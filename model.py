"""Features, model bake-off, and scoring. One pooled model for all stocks.

Question the model answers: "will this stock close higher 5 trading days from now?"
Output per stock: probability of up (the ML score, 0-100).
"""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler

HORIZON = 5         # trading days ahead
MIN_DAYS = 120      # price history a stock needs before it can be scored
GAP = HORIZON       # train/test gap so overlapping labels never leak
MIN_AUC = 0.52      # below this the model has no usable edge: everything is HOLD
DECAY_HALF_LIFE = 365.0  # recency weighting half-life in calendar days

FEATURES = [
    "ret1", "ret2", "ret3", "ret5", "ret10", "ret20", "ret60",
    "vs_sma10", "vs_sma20", "vs_sma50", "sma10_50", "rsi", "macd_hist",
    "vol5", "vol20", "vol_ratio", "volume_ratio", "off_high60", "off_low60", "sharpe20",
    "mkt_ret1", "mkt_ret5", "mkt_ret20", "rel_ret1", "rel_ret5", "rel_ret20",
    "rank_ret5", "rank_ret20", "rank_rsi", "rank_vol20", "rank_volume_ratio",
]


# ---------- features ----------
def stock_features(df):
    c, v = df["Close"], df["Volume"]
    r = c.pct_change()
    f = pd.DataFrame(index=df.index)
    for n in (1, 2, 3, 5, 10, 20, 60):
        f[f"ret{n}"] = c.pct_change(n)
    f["vs_sma10"] = c / c.rolling(10).mean() - 1
    f["vs_sma20"] = c / c.rolling(20).mean() - 1
    f["vs_sma50"] = c / c.rolling(50).mean() - 1
    f["sma10_50"] = c.rolling(10).mean() / c.rolling(50).mean() - 1
    d = c.diff()
    gain = d.clip(lower=0).rolling(14).mean()
    loss = (-d.clip(upper=0)).rolling(14).mean()
    f["rsi"] = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    f["macd_hist"] = (macd - macd.ewm(span=9, adjust=False).mean()) / c
    f["vol5"] = r.rolling(5).std()
    f["vol20"] = r.rolling(20).std()
    f["vol_ratio"] = f["vol5"] / f["vol20"]
    f["volume_ratio"] = np.log1p(v / v.rolling(20).mean())
    f["off_high60"] = c / c.rolling(60).max() - 1
    f["off_low60"] = c / c.rolling(60).min() - 1
    f["sharpe20"] = f["ret20"] / (f["vol20"] * np.sqrt(20) + 1e-9)
    return f.replace([np.inf, -np.inf], np.nan)


def build_panel(prices):
    """One row per (stock, date). Stocks with < MIN_DAYS of history are left out."""
    feats = {}
    for name, df in prices.items():
        if len(df) < MIN_DAYS:
            continue
        f = stock_features(df)
        c = df["Close"]
        future = c.shift(-HORIZON)
        f["y"] = np.where(future.notna(), (future > c).astype(float), np.nan)
        feats[name] = f
    if not feats:
        return pd.DataFrame()
    for col in ("ret1", "ret5", "ret20"):  # market mood & relative returns
        avg = pd.concat([f[col] for f in feats.values()], axis=1).mean(axis=1)
        for f in feats.values():
            f[f"mkt_{col}"] = avg.reindex(f.index)
            f[f"rel_{col}"] = f[col] - f[f"mkt_{col}"]
    panel = pd.concat(feats, names=["stock", "date"]).reset_index()
    for col in ("ret5", "ret20", "rsi", "vol20", "volume_ratio"):
        panel[f"rank_{col}"] = panel.groupby("date")[col].rank(pct=True)
    return panel


# ---------- models ----------
def candidates():
    """Fresh, heavily regularised models suited for noisy daily equity panels."""
    return {
        "Logistic Regression (L1)": make_pipeline(
            RobustScaler(),
            LogisticRegression(C=0.01, l1_ratio=1.0, solver="saga", max_iter=500, random_state=0),
        ),
        "Logistic Regression (L2)": make_pipeline(
            RobustScaler(),
            LogisticRegression(C=0.005, max_iter=500),
        ),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, min_samples_leaf=60, max_features=0.4,
            n_jobs=-1, random_state=0,
        ),
        "Gradient Boosting": HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.03, max_iter=150, min_samples_leaf=120,
            l2_regularization=10.0, random_state=0,
        ),
    }


def _recency_weights(dates_arr, ref_date):
    ref = np.datetime64(ref_date)
    arr = dates_arr.astype("datetime64[ns]")
    days_ago = np.maximum(0.0, (ref.astype("datetime64[ns]") - arr).astype("timedelta64[D]").astype(float))
    return np.exp(-np.log(2.0) * days_ago / DECAY_HALF_LIFE)


def _fit_model(estimator, X, y, sample_weight):
    if hasattr(estimator, "steps"):
        estimator.fit(X, y, logisticregression__sample_weight=sample_weight)
    else:
        estimator.fit(X, y, sample_weight=sample_weight)


class Predictor:
    """The chosen model (or the average of all candidates, for 'Blend')."""

    def __init__(self, name, X, y, sample_weight=None):
        self.names = list(candidates()) if name == "Blend" else [name]
        self.models = []
        for n in self.names:
            m = candidates()[n]
            if sample_weight is not None:
                _fit_model(m, X, y, sample_weight)
            else:
                m.fit(X, y)
            self.models.append(m)

    def predict(self, X):
        return np.mean([m.predict_proba(X)[:, 1] for m in self.models], axis=0)


def walk_forward(data, n_folds=6, test_share=0.5):
    """Train on the past, test on the next block, roll forward. Returns out-of-sample
    predictions for every candidate. No test row is ever seen in training."""
    dates = np.sort(data["date"].unique())
    start = int(len(dates) * (1 - test_share))
    edges = np.linspace(start, len(dates), n_folds + 1).astype(int)
    d, X, y = data["date"].values, data[FEATURES].values, data["y"].values
    names = list(candidates())
    oof = {n: np.full(len(data), np.nan) for n in names + ["Baseline"]}
    for k in range(n_folds):
        test = d >= dates[edges[k]]
        if k < n_folds - 1:
            test &= d < dates[edges[k + 1]]
        cutoff = dates[edges[k] - GAP]
        train = d < cutoff
        if train.sum() < 500 or not test.any():
            continue
        sw = _recency_weights(d[train], cutoff)
        oof["Baseline"][test] = float(np.average(y[train], weights=sw))
        for n, m in candidates().items():
            _fit_model(m, X[train], y[train], sw)
            oof[n][test] = m.predict_proba(X[test])[:, 1]
    oof["Blend"] = np.mean([oof[n] for n in names], axis=0)
    keep = ~np.isnan(oof["Baseline"])
    return y[keep], {n: p[keep] for n, p in oof.items()}, d[keep]


def _scores(y, p):
    return {"accuracy": accuracy_score(y, p >= 0.5),
            "logloss": log_loss(y, np.clip(p, 1e-4, 1 - 1e-4)),
            "auc": roc_auc_score(y, p)}


# ---------- explain ----------
def explain(row):
    """Plain-language context (what the chart looks like), not the model's reasoning."""
    out = [f"{'Up' if row.ret20 >= 0 else 'Down'} {abs(row.ret20) * 100:.1f}% in the last 20 days",
           "Above its 50-day average" if row.vs_sma50 > 0 else "Below its 50-day average"]
    if row.rsi >= 70:
        out.append(f"Overbought (RSI {row.rsi:.0f})")
    elif row.rsi <= 30:
        out.append(f"Oversold (RSI {row.rsi:.0f})")
    elif row.off_high60 > -0.02:
        out.append("Near its 60-day high")
    return out


# ---------- run ----------
def run(prices):
    """Returns (per-stock results, report). Raises ValueError if there is too little data."""
    panel = build_panel(prices)
    if panel.empty:
        raise ValueError("No stock has enough history to train on.")
    data = panel.dropna(subset=FEATURES + ["y"]).reset_index(drop=True)
    if data["stock"].nunique() < 3 or data["date"].nunique() < 400:
        raise ValueError("Not enough history across enough stocks to train and test.")

    y, oof, oof_dates = walk_forward(data)
    table = {n: _scores(y, p) for n, p in oof.items() if n != "Baseline"}
    baseline = {"accuracy": float(y.mean()),  # accuracy of always guessing "up"
                "logloss": log_loss(y, oof["Baseline"])}
    best = min(table, key=lambda n: table[n]["logloss"])
    p_oof = oof[best]

    buy_at = float(max(0.5, np.quantile(p_oof, 0.8)))
    sell_at = float(min(0.5, np.quantile(p_oof, 0.2)))
    buys, sells = p_oof >= buy_at, p_oof <= sell_at
    enabled = table[best]["auc"] >= MIN_AUC
    auc = table[best]["auc"]
    verdict = ("Useful edge: still no guarantee." if auc >= 0.56 else
               "Small edge: treat signals as one input, not a decision." if enabled else
               "No reliable edge right now: all signals are set to HOLD.")

    report = {
        "model": best, "verdict": verdict, "signals_enabled": bool(enabled),
        "tested_rows": int(len(y)),
        "tested_from": str(pd.Timestamp(oof_dates.min()).date()),
        "tested_to": str(pd.Timestamp(oof_dates.max()).date()),
        "up_rate": float(y.mean()), "buy_at": buy_at, "sell_at": sell_at,
        "buy": {"n": int(buys.sum()), "hit": float(y[buys].mean()) if buys.any() else None},
        "sell": {"n": int(sells.sum()), "hit": float(1 - y[sells].mean()) if sells.any() else None},
        "baseline": baseline,
        "candidates": [{"name": n, **s, "picked": n == best} for n, s in table.items()],
    }

    # Final model: refit the winner on all labelled history with recency weights, score the latest day.
    final_sw = _recency_weights(data["date"].values, data["date"].max())
    final = Predictor(best, data[FEATURES].values, data["y"].values, sample_weight=final_sw)
    latest = panel.sort_values("date").groupby("stock").tail(1)
    latest = latest.dropna(subset=FEATURES)
    results = {}
    for row, p in zip(latest.itertuples(), final.predict(latest[FEATURES].values)):
        sig = "BUY" if p >= buy_at else "SELL" if p <= sell_at else "HOLD"
        results[row.stock] = {"prob_up": float(p),
                              "signal": sig if enabled else "HOLD",
                              "why": explain(row)}
    return results, report
