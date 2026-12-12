"""Settle the model's own picks against finished matches.

This is what puts the green tick and the red cross on screen, and it is a
walk-forward replay rather than a look-back, which is the whole point.

WHY NOT JUST RE-PREDICT THE MATCH NOW
The obvious implementation runs today's model over a match that has already been
played and compares it to the result. That is cheating, and it flatters the
model. Those ratings were fitted using that match's own result and every later
one, so a pick scored that way is being marked against its own answer.

So the model is rebuilt as of each match's date - trained only on what had
happened before kick-off - and the picks are settled against what followed. The
same rule the backtest uses, for the same reason.

WHAT IS SCORED
Every market the model priced, not just its best pick. A hit rate built from
only the selections that looked likeliest would be a much better-looking number
that means nothing, because the markets the model got wrong are the ones that
would tell you whether to trust it.

None means "cannot be told from the data", never a guess: a shots market on a
Danish match has no shots column to settle against, so it is left out of both
the hits and the misses rather than counted either way.
"""
import datetime
from typing import Any, Dict, List, Optional

from .markets import evaluate


def score_match(model, m) -> Optional[Dict[str, Any]]:
    """One match: every priced pick, settled, plus the running totals.

    `model` must already be fitted with asof <= m.date.
    """
    pred = model.predict(m.home, m.away)
    if not pred:
        return None

    # Every priced selection, settled. This is what the page lists, because a
    # tick or a cross against each prediction is the point.
    picks: List[Dict[str, Any]] = []
    by_group: Dict[str, Dict[str, int]] = {}
    # Highest-probability selection per market code. See score_note for why the
    # headline number uses these and not all of `picks`.
    best: Dict[str, Dict[str, Any]] = {}
    skipped = 0

    for row in pred.get("rows") or []:
        code, sel, group = row.get("code"), row.get("sel"), row.get("group") or ""
        prob = row.get("prob")
        outcome = evaluate(code, sel, m)
        if outcome is None:
            skipped += 1
            continue
        pick = {
            "group": group,
            "code": code,
            "selection": sel,
            "label": row.get("label"),
            "prob": round(prob, 4) if isinstance(prob, (int, float)) else None,
            "result": outcome,
        }
        picks.append(pick)
        g = by_group.setdefault(group, {"won": 0, "lost": 0})
        g["won" if outcome == "Won" else "lost"] += 1
        if code not in best or (pick["prob"] or 0.0) > (best[code]["prob"] or 0.0):
            best[code] = pick

    picks.sort(key=lambda p: (-(p["prob"] or 0.0), p["group"]))

    # The scored set: one pick per market, the one the model rates highest.
    scored = sorted(best.values(), key=lambda p: (-(p["prob"] or 0.0), p["group"]))
    won = sum(1 for p in scored if p["result"] == "Won")
    lost = len(scored) - won

    return {
        "div": m.div,
        "league": model_league(model),
        "date": m.date.isoformat(),
        "home": m.home,
        "away": m.away,
        "score": f"{m.fthg}-{m.ftag}",
        "halfTime": (f"{m.hthg}-{m.htag}"
                     if m.hthg is not None and m.htag is not None else None),
        "picks": picks,
        "scored": scored,
        "won": won,
        "lost": lost,
        "skipped": skipped,
        "hitRate": round(100.0 * won / (won + lost), 1) if (won + lost) else None,
        "topPickWon": scored[0]["result"] == "Won" if scored else None,
        "byGroup": by_group,
        "actual": {
            "shots": (m.hs + m.as_) if m.hs is not None and m.as_ is not None else None,
            "onTarget": ((m.hst + m.ast)
                         if m.hst is not None and m.ast is not None else None),
            "bookings": ((m.cards_h + m.cards_a)
                         if m.cards_h is not None and m.cards_a is not None else None),
            "corners": (m.hc + m.ac) if m.hc is not None and m.ac is not None else None,
            "btts": bool(m.fthg > 0 and m.ftag > 0),
            "goals": m.fthg + m.ftag,
        },
    }


_LEAGUE = {}


def model_league(model) -> str:
    """League name for a fitted model, kept out of the hot path."""
    div = getattr(model, "div", None)
    return _LEAGUE.get(div, div or "")


def run(by_div, days: int = 14, limit: int = 60, refit_days: int = 7,
        div_filter: str = "") -> Dict[str, Any]:
    """Walk forward over recently finished matches and settle every pick.

    `days` is how far back to look, `limit` the most recent matches to report.
    Refitting on a timer rather than per match is the same trade the backtest
    makes: a model refitted for every match would be slower and no more honest,
    since it is still trained only on the past.
    """
    from .model import LeagueModel

    today = datetime.date.today()
    start = today - datetime.timedelta(days=max(1, days))
    divs = [div_filter] if div_filter and div_filter in by_div else list(by_div)

    out: List[Dict[str, Any]] = []
    skipped_no_result = 0
    for div in divs:
        ms = by_div.get(div) or []
        test = [m for m in ms if m.played and start <= m.date < today]
        if not test:
            continue
        model, last_fit = None, None
        for m in test:
            if model is None or (m.date - last_fit).days >= refit_days:
                try:
                    model = LeagueModel(ms, m.date)
                except Exception:
                    model = None
                last_fit = m.date
                if model is not None:
                    model.div = div
            if model is None:
                continue
            rec = score_match(model, m)
            if rec is None:
                skipped_no_result += 1
                continue
            out.append(rec)

    out.sort(key=lambda r: (r["date"], r["div"]))
    if limit and len(out) > limit:
        out = out[-limit:]
    return summarise(out, skipped_no_result)


def summarise(records, skipped_no_result: int = 0) -> Dict[str, Any]:
    """Totals across the matches, by market group and overall.

    EVERYTHING here counts the SCORED picks - one per market, the model's own
    choice - not every selection. The distinction is not pedantic, it is the
    difference between a number that means something and one that cannot.

    Almost every market here is offered as a mutually exclusive, exhaustive set:
    Over and Under, Yes and No, 1 / X / 2. Exactly one selection in each set
    wins, by construction. Count all of them and the hit rate is pinned near
    50% no matter how good the model is - the first run of this reported 50.0%
    for Corners, Bookings, Shots, Shots on Target, Team Goals and Total Goals,
    every one of them exactly 50.0%, which is what arithmetic does when one of
    two outcomes must land. Double Chance landed on exactly 66.7% for the same
    reason across three selections.

    So the scorecard marks the model's pick and scores that. If it says Over 2.5
    at 62%, the question is whether Over 2.5 arrived more often than 62% of the
    time - and now the answer can be yes or no.
    """
    won = sum(r["won"] for r in records)
    lost = sum(r["lost"] for r in records)
    decided = won + lost

    groups: Dict[str, Dict[str, Any]] = {}
    for r in records:
        for p in r.get("scored") or []:
            e = groups.setdefault(p["group"], {"won": 0, "lost": 0})
            e["won" if p["result"] == "Won" else "lost"] += 1

    group_rows = []
    for g, e in groups.items():
        d = e["won"] + e["lost"]
        group_rows.append({
            "group": g,
            "won": e["won"],
            "lost": e["lost"],
            "hitRate": round(100.0 * e["won"] / d, 1) if d else None,
        })
    group_rows.sort(key=lambda x: (-(x["hitRate"] or 0.0), x["group"]))

    top_won = [r["topPickWon"] for r in records if r.get("topPickWon") is not None]
    return {
        "matches": records,
        "count": len(records),
        "won": won,
        "lost": lost,
        "undecidable": sum(r["skipped"] for r in records),
        "skippedNoResult": skipped_no_result,
        "listedPicks": sum(len(r.get("picks") or []) for r in records),
        "scoredPicks": decided,
        "hitRate": round(100.0 * won / decided, 1) if decided else None,
        "topPickRate": (round(100.0 * sum(1 for t in top_won if t) / len(top_won), 1)
                        if top_won else None),
        "byGroup": group_rows,
        "note": (
            "Ticks and crosses are shown against every priced prediction. The "
            "hit rate counts only the model's own pick per market - Over or "
            "Under, Yes or No, one of 1/X/2 - because those sets are mutually "
            "exclusive: exactly one of them must win, so counting all of them "
            "returns 50% by arithmetic and measures nothing. Each figure is a "
            "hit rate, not an edge: a market the model calls 55% should land "
            "about 55% of the time, and the app does not claim more than that."
        ),
    }