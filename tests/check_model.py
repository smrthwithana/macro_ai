"""Sanity checks that the model neither fools itself nor misses real patterns.

1. Pure random-walk prices: nothing is predictable, so the out-of-sample AUC must
   sit near 0.5. If it does not, the pipeline is leaking future data.
2. Prices with a planted weak momentum pattern: the model must find it.

Run from the project folder:  python tests/check_model.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import data
import model
from stocks import STOCKS


def best_auc(planted):
    prices = data.demo_prices(STOCKS, planted=planted)
    _, report = model.run(prices)
    auc = max(c["auc"] for c in report["candidates"] if c["picked"])
    return auc, report


null_auc, _ = best_auc(planted=False)
print(f"random walk   : AUC {null_auc:.3f}  (expect ~0.50)")
planted_auc, rep = best_auc(planted=True)
print(f"planted signal: AUC {planted_auc:.3f}  model={rep['model']}  (expect clearly above 0.50)")

assert null_auc < 0.54, "Model finds 'signal' in pure noise: possible data leakage"
assert planted_auc > 0.54, "Model misses a planted pattern"
print("PASS")
