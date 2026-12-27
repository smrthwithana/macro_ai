# Macro AI v2

Buy / hold / sell signals for 15 large Indian stocks. Three screens: **Home** (today's call),
**Dashboard** (all stocks, tap one for its chart), **ML Score** (how much to trust the model).

## Run it

```
pip install -r requirements.txt
python update.py            # downloads prices, trains, writes web/data.js (about a minute)
```
Then double-click `web/index.html`. Re-run `python update.py` after each market close.

No internet? `python update.py --demo` fills the app with simulated prices so you can look around
(the app shows a "DEMO DATA" banner).

## What it does

- **Question:** will this stock close higher 5 trading days from now?
- **Score (0-100):** the model's probability of "higher". 50 is a coin flip.
- **Signal:** BUY for the top ~20% of historical scores, SELL for the bottom ~20%, otherwise HOLD.
  Signals last about 5 trading days; refresh after that.
- **Model:** one model trained on all stocks together. Logistic regression, random forest, gradient
  boosting and an average of the three are tested head to head; the one with the lowest error wins.
  All are small and heavily regularised, because stock data is mostly noise.
- **Honest testing:** walk-forward (train on the past, test on the next block, roll forward) with a
  5-day gap so no future price leaks in. The ML Score page shows the results against simply guessing "up".
- **Safety switch:** if the model's ranking skill (AUC) is below 0.52, every signal becomes HOLD.
- **Features:** 1/5/10/20-day returns, distance from 10/50-day averages, RSI, MACD, volatility,
  volume surge, distance from 60-day high, and the average mood of the 15 stocks.

## Notes

- Jio Platforms and NSE listed in late 2026, so they show "too new to score" until they have 120
  trading days of prices. They unlock on their own. NSE trades on BSE only (symbol `544937.BO`);
  if Yahoo uses a different symbol, edit `stocks.py`.
- The model is chosen using the same tests it is graded on, so reported accuracy is slightly optimistic.
- `python tests/check_model.py` proves the pipeline finds nothing in random noise (no data leakage)
  and does find a planted pattern.
- Educational project, not financial advice.

## Files

| File | Purpose |
|---|---|
| `stocks.py` | The 15 stocks (edit to add or remove) |
| `data.py` | Download prices (or simulate them) |
| `model.py` | Features, model comparison, scoring |
| `update.py` | One command that runs everything |
| `web/index.html` | The app (Home, Dashboard, ML Score) |
| `tests/check_model.py` | Leakage and detection checks |
