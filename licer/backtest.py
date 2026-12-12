"""
Walk-forward backtest.

For every past match in the test period the model is refitted using ONLY
matches played before that date, predicts the match, and is scored against
what really happened (and against the bookmakers' own probabilities).
Nothing in the future is ever used, so the numbers are an honest picture
of how the model would have done.
"""
import math
from datetime import date, datetime

from .config import MODEL_PARAMS
from .markets import remove_margin
from .model import LeagueModel, over_from_pmf

EPS = 1e-9
THRESHOLDS = (0.0, 0.03, 0.05, 0.08, 0.10, 0.15)
CORNER_LINE = 9.5
CARD_LINES = (3.5, 4.5)


def _ll(p, hit):
    return -math.log(max(EPS, p if hit else 1 - p))


def _ll3(probs, idx):
    return -math.log(max(EPS, probs[idx]))


def _brier3(probs, idx):
    return sum((probs[i] - (1.0 if i == idx else 0.0)) ** 2 for i in range(3))


def collect(by_div, start, end=None, params=None, refit_days=7,
            extras=True, progress=None):
    """Return one record per test match."""
    recs = []
    divs = list(by_div)
    for di, div in enumerate(divs):
        ms = by_div[div]
        test = [m for m in ms if m.date >= start and (end is None or m.date <= end)]
        model, last_fit, base = None, None, {}
        for m in test:
            if model is None or (m.date - last_fit).days >= refit_days:
                model = LeagueModel(ms, m.date, params, extras=extras)
                last_fit = m.date
                if extras:
                    train = [x for x in ms if x.date < m.date and x.hc is not None
                             and x.cards_h is not None]
                    n = max(1, len(train))
                    base = {"cor": sum(1 for x in train if x.hc + x.ac > CORNER_LINE) / n}
                    for ln in CARD_LINES:
                        base[f"crd{ln}"] = sum(
                            1 for x in train if x.cards_h + x.cards_a > ln) / n
            pr = model.predict(m.home, m.away)
            rec = {
                "div": div, "date": m.date.isoformat(),
                "y": {"H": 0, "D": 1, "A": 2}[m.result],
                "p": (pr["p_home"], pr["p_draw"], pr["p_away"]),
                "b365": tuple(m.b365.get(k) for k in ("1", "X", "2")),
                "o25_hit": (m.fthg + m.ftag) > 2.5, "p_o25": pr["p_over25"],
                "btts_hit": m.fthg > 0 and m.ftag > 0, "p_btts": pr["p_btts"],
                "b365_ou": (m.b365.get("O2.5"), m.b365.get("U2.5")),
            }
            mk = [m.mkt.get(k) for k in ("1", "X", "2")]
            rec["mkt"] = remove_margin(mk) if all(mk) else None
            mo = (m.mkt.get("O2.5"), m.mkt.get("U2.5"))
            rec["mkt_o25"] = remove_margin(list(mo))[0] if all(mo) else None
            rec["base_btts"] = None
            if extras and pr["pmf_corners"] is not None and m.hc is not None:
                rec["cor"] = (over_from_pmf(pr["pmf_corners"], CORNER_LINE),
                              (m.hc + m.ac) > CORNER_LINE, base.get("cor"))
                rec["crd"] = [(ln, over_from_pmf(pr["pmf_cards"], ln),
                               (m.cards_h + m.cards_a) > ln, base.get(f"crd{ln}"))
                              for ln in CARD_LINES]
            recs.append(rec)
        if progress:
            progress(di + 1, len(divs), div)
    return recs


def score(recs):
    n = len(recs)
    out = {"matches": n}
    if not n:
        return out

    # --- 1X2 ---------------------------------------------------------
    ll_m = sum(_ll3(r["p"], r["y"]) for r in recs) / n
    br_m = sum(_brier3(r["p"], r["y"]) for r in recs) / n
    acc_m = sum(1 for r in recs if max(range(3), key=lambda i: r["p"][i]) == r["y"]) / n
    with_mkt = [r for r in recs if r["mkt"]]
    out["x12"] = {"model_logloss": ll_m, "model_brier": br_m, "model_accuracy": acc_m}
    if with_mkt:
        k = len(with_mkt)
        out["x12"].update({
            "n_with_market": k,
            "model_logloss_same": sum(_ll3(r["p"], r["y"]) for r in with_mkt) / k,
            "market_logloss": sum(_ll3(r["mkt"], r["y"]) for r in with_mkt) / k,
            "market_brier": sum(_brier3(r["mkt"], r["y"]) for r in with_mkt) / k,
            "market_accuracy": sum(1 for r in with_mkt if max(
                range(3), key=lambda i: r["mkt"][i]) == r["y"]) / k,
            "always_home_accuracy": sum(1 for r in with_mkt if r["y"] == 0) / k,
        })
        curve = []
        for w in (0.0, 0.25, 0.5, 0.75, 1.0):   # weight on the MODEL
            tot = 0.0
            for r in with_mkt:
                b = [w * r["p"][i] + (1 - w) * r["mkt"][i] for i in range(3)]
                tot += _ll3(b, r["y"])
            curve.append((w, tot / k))
        out["x12"]["blend_curve"] = curve

    # --- calibration of the model's favourite ------------------------------
    bins = [(0, .40), (.40, .50), (.50, .60), (.60, .70), (.70, 1.01)]
    cal = []
    for lo, hi in bins:
        pick = [(max(r["p"]), max(range(3), key=lambda i: r["p"][i]) == r["y"])
                for r in recs if lo <= max(r["p"]) < hi]
        if pick:
            cal.append({"range": f"{int(lo*100)}-{min(100,int(hi*100))}%",
                        "n": len(pick),
                        "predicted": sum(p for p, _ in pick) / len(pick),
                        "actual": sum(1 for _, h in pick if h) / len(pick)})
    out["calibration"] = cal

    # --- goals markets ---------------------------------------------------
    out["ou25"] = {"model_logloss": sum(_ll(r["p_o25"], r["o25_hit"]) for r in recs) / n,
                   "base_rate_logloss": None}
    rate = sum(1 for r in recs if r["o25_hit"]) / n
    out["ou25"]["base_rate_logloss"] = sum(_ll(rate, r["o25_hit"]) for r in recs) / n
    mo = [r for r in recs if r["mkt_o25"] is not None]
    if mo:
        out["ou25"]["market_logloss"] = sum(_ll(r["mkt_o25"], r["o25_hit"]) for r in mo) / len(mo)
        out["ou25"]["model_logloss_same"] = sum(_ll(r["p_o25"], r["o25_hit"]) for r in mo) / len(mo)
    out["btts"] = {"model_logloss": sum(_ll(r["p_btts"], r["btts_hit"]) for r in recs) / n}
    rate = sum(1 for r in recs if r["btts_hit"]) / n
    out["btts"]["base_rate_logloss"] = sum(_ll(rate, r["btts_hit"]) for r in recs) / n

    # --- corners / cards ---------------------------------------------------
    cr = [r for r in recs if "cor" in r and r["cor"][2] is not None]
    if cr:
        out["corners"] = {
            "line": CORNER_LINE, "n": len(cr),
            "model_logloss": sum(_ll(r["cor"][0], r["cor"][1]) for r in cr) / len(cr),
            "base_rate_logloss": sum(_ll(min(.99, max(.01, r["cor"][2])), r["cor"][1])
                                     for r in cr) / len(cr)}
    cd = []
    for ln in CARD_LINES:
        rows = [(r_[1], r_[2], r_[3]) for r in recs if "crd" in r for r_ in r["crd"]
                if r_[0] == ln and r_[3] is not None]
        if rows:
            cd.append({"line": ln, "n": len(rows),
                       "model_logloss": sum(_ll(p, h) for p, h, b in rows) / len(rows),
                       "base_rate_logloss": sum(_ll(min(.99, max(.01, b)), h)
                                                for p, h, b in rows) / len(rows)})
    out["cards"] = cd

    # --- value betting simulation at Bet365 prices ---------------------------
    def sim(kind, blend):
        res = {}
        for th in THRESHOLDS:
            n_b = won = 0
            profit = 0.0
            for r in recs:
                if kind == "x12":
                    if not all(r["b365"]) or (blend and not r["mkt"]):
                        continue
                    probs = r["p"] if not blend else [
                        0.5 * r["p"][i] + 0.5 * r["mkt"][i] for i in range(3)]
                    for i in range(3):
                        e = probs[i] * r["b365"][i] - 1
                        if e >= th:
                            n_b += 1
                            if r["y"] == i:
                                won += 1
                                profit += r["b365"][i] - 1
                            else:
                                profit -= 1
                else:
                    o, u = r["b365_ou"]
                    if not (o and u):
                        continue
                    for prob, odd, hit in ((r["p_o25"], o, r["o25_hit"]),
                                           (1 - r["p_o25"], u, not r["o25_hit"])):
                        if prob * odd - 1 >= th:
                            n_b += 1
                            if hit:
                                won += 1
                                profit += odd - 1
                            else:
                                profit -= 1
            res[str(th)] = {"bets": n_b, "won": won, "profit": profit,
                            "roi": (profit / n_b * 100) if n_b else 0.0}
        return res

    out["value_x12"] = sim("x12", False)
    out["value_x12_blend"] = sim("x12", True)
    out["value_ou25"] = sim("ou", False)
    return out


def run_backtest(by_div, start=date(2025, 8, 1), end=None, params=None,
                 refit_days=14, extras=True, progress=None):
    recs = collect(by_div, start, end, params, refit_days, extras, progress)
    res = score(recs)
    res["meta"] = {
        "start": start.isoformat(),
        "end": (end.isoformat() if end else None),
        "made_at": datetime.now().isoformat(timespec="minutes"),
        "params": dict(MODEL_PARAMS, **(params or {})),
        "leagues": sorted(by_div),
        "refit_days": refit_days,
    }
    return res


def plain_english(res):
    """A few honest, readable conclusions for the Model Check page."""
    out = []
    x = res.get("x12", {})
    n = res.get("matches", 0)
    if not n:
        return ["Not enough past matches to test the model."]
    out.append(f"Tested on {n} real matches. Every prediction only used games played before that match.")
    acc, macc = x.get("model_accuracy"), x.get("market_accuracy")
    if acc is not None:
        line = f"Picking the most likely result (home/draw/away), the model was right {acc*100:.1f}% of the time"
        if macc is not None:
            line += f"; the bookmakers' favourite was right {macc*100:.1f}%"
        out.append(line + ".")
    if "market_logloss" in x:
        ml, bl = x["model_logloss_same"], x["market_logloss"]
        if ml < bl:
            out.append("On probability quality (log loss) the model beat the bookmakers on this sample.")
        else:
            gap = (ml - bl) / bl * 100
            out.append(f"The bookmakers' probabilities were sharper than the model's (about {gap:.1f}% better). "
                       "That is normal: their odds already contain a lot of information.")
        curve = x.get("blend_curve") or []
        if curve:
            best = min(curve, key=lambda c: c[1])
            out.append(f"Best mix of model and market was {int(best[0]*100)}% model / {int((1-best[0])*100)}% market.")
    v = res.get("value_x12", {}).get("0.05")
    if v and v["bets"]:
        word = "profit" if v["profit"] > 0 else "loss"
        out.append(f"If you had bet every 1X2 selection the model rated 5%+ better than Bet365's price, "
                   f"that was {v['bets']} bets, {v['won']} won, a {word} of {abs(v['profit']):.1f} units "
                   f"(ROI {v['roi']:+.1f}%).")
    for key, label in (("ou25", "Over/Under 2.5 goals"), ("btts", "Both teams to score")):
        d = res.get(key)
        if d and d.get("base_rate_logloss"):
            better = d["model_logloss"] < d["base_rate_logloss"]
            out.append(f"{label}: model {'beat' if better else 'did NOT beat'} the simple 'always use the league average' guess.")
    c = res.get("corners")
    if c:
        better = c["model_logloss"] < c["base_rate_logloss"]
        out.append(f"Corners over {c['line']}: model {'beat' if better else 'did NOT beat'} the league-average guess. "
                   "Treat corner and card tips as low confidence.")
    return out
