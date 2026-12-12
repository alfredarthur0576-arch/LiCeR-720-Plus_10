"""
Pick the model settings (memory length, shrinkage, low-score correction).

Settings are chosen using matches from Aug 2025 - Jan 2026 only.
Feb 2026 onwards is kept aside as an untouched hold-out to check the
chosen settings were not just lucky.

Run:  python tools/tune.py
"""
import itertools
import os
import sys
import time
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer.appstate import AppState  # noqa: E402
from licer.backtest import collect, score  # noqa: E402


def main():
    s = AppState()
    tune_start, tune_end = date(2025, 8, 1), date(2026, 1, 31)
    hold_start = date(2026, 2, 1)
    results = []
    grid = list(itertools.product((200, 300, 450, 700), (3, 6, 10), (-0.05,)))
    for hl, k, rho in grid:
        t = time.time()
        params = dict(half_life=float(hl), prior_k=float(k), rho=rho, iters=40)
        recs = collect(s.by_div, tune_start, tune_end, params, refit_days=14, extras=False)
        sc = score(recs)
        ll = sc["x12"]["model_logloss"]
        results.append((ll, hl, k, rho))
        print(f"half_life={hl:4d} prior_k={k:3d} rho={rho:5.2f}  1X2 logloss={ll:.4f}  ({time.time()-t:.0f}s)")
    results.sort()
    _, hl, k, _ = results[0]
    print(f"\nBest memory settings: half_life={hl}, prior_k={k}")
    best_rho, best_ll = None, 9
    for rho in (0.0, -0.05, -0.1, -0.15):
        params = dict(half_life=float(hl), prior_k=float(k), rho=rho, iters=40)
        sc = score(collect(s.by_div, tune_start, tune_end, params, 14, False))
        ll = sc["x12"]["model_logloss"] + sc["ou25"]["model_logloss"]
        print(f"rho={rho:5.2f}  combined 1X2+O/U logloss={ll:.4f}")
        if ll < best_ll:
            best_rho, best_ll = rho, ll
    print(f"\nChosen: half_life={hl} prior_k={k} rho={best_rho}")
    params = dict(half_life=float(hl), prior_k=float(k), rho=best_rho, iters=60)
    sc = score(collect(s.by_div, hold_start, None, params, 14, False))
    x = sc["x12"]
    print(f"\nHOLD-OUT ({hold_start} onwards, {sc['matches']} matches): "
          f"model logloss {x['model_logloss_same']:.4f} vs market {x['market_logloss']:.4f}, "
          f"accuracy model {x['model_accuracy']*100:.1f}% vs market {x['market_accuracy']*100:.1f}%")


if __name__ == "__main__":
    main()
