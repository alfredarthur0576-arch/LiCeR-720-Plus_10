"""In-app data refresh (v1.1): results, fixtures and bookmaker odds.

One pipeline behind Settings -> "Refresh data", each stage fail-soft per
league so one dead feed never blocks the others:

1. RESULTS - football-data.co.uk per-season CSVs
   https://www.football-data.co.uk/mmz4281/<YYZZ>/<DIV>.csv
   downloaded into DATA_DIR with atomic replace (old file kept as .bak),
   then verified through the app's own loader.
2. FIXTURES - TheSportsDB upcoming events (next matchday per league),
   team names resolved onto the app's own club names, written as
   _upcoming_fixtures.csv in the usual layout. League ids are resolved at
   runtime from search_all_leagues.php - never guessed.
3. ODDS - The Odds API via licer.oddsfeed (free key, credit-guarded:
   refuses to fetch when the cached monthly usage is within one full
   refresh of the budget the user set in Settings).

Every function takes the AppState (so tests/tools can point it at temp
dirs) and a progress callback receiving human-readable status lines.
Nothing here touches Qt; the Settings page runs it on a worker thread.
"""
import csv
import datetime
import json
import os
import re
import shutil
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from . import dataio, oddsfeed
from .config import (DATA_DIR, FIXTURES_FILE, LEAGUES,
                     THESPORTSDB_LEAGUE_NAMES)

UA = {"User-Agent": "LiCeR-720+/1.1 (personal football analysis tool)"}
SPORTSDB = "https://www.thesportsdb.com/api/v1/json/3"
RESULTS_BASE = "https://www.football-data.co.uk/mmz4281"


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _get_json(url, timeout=25):
    return json.loads(_get(url, timeout).decode("utf-8"))


# ---------------------------------------------------------------------------
# 1. Results
# ---------------------------------------------------------------------------
def _season_code(state):
    """'2627' for the 2026-27 season, derived from the newest loaded match
    (falling back to the calendar: seasons start in July)."""
    if state.asof:
        y = state.asof.year if state.asof.month >= 7 else state.asof.year - 1
    else:
        now = datetime.date.today()
        y = now.year if now.month >= 7 else now.year - 1
    return f"{str(y)[2:]}{str(y + 1)[2:]}"


def refresh_results(state, progress=lambda m: None):
    """Download the current season's result CSV for every loaded division.
    Returns {div: (rows, ok, message)}."""
    from .config import ESPN_ONLY_DIVS
    code = _season_code(state)
    divs = [d for d in state.leagues()] or list(LEAGUES)
    espn_only = [d for d in divs if d in ESPN_ONLY_DIVS]
    divs = [d for d in divs if d not in ESPN_ONLY_DIVS]
    out = {}
    for d in espn_only:
        progress(f"Results: {d} kept from ESPN backfill (no football-data.co.uk file).")
        out[d] = (0, True, "espn-backfill")
    for div in divs:
        url = f"{RESULTS_BASE}/{code}/{div}.csv"
        path = os.path.join(state.data_dir, f"{div}_{code[:2]}{code[2:]}.csv")
        # Keep the repo's naming shape: DIV_YYYY-YY.csv via season label.
        y = int(code[:2])
        year = 2000 + y
        path = os.path.join(state.data_dir, f"{div}_{year}-{y + 1:02d}.csv")
        try:
            progress(f"Results: {div} ({LEAGUES.get(div, div)})...")
            blob = _get(url)
            if len(blob) < 200 or b"HomeTeam" not in blob[:4000]:
                raise ValueError("downloaded file does not look like a results CSV")
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(blob)
            if os.path.exists(path):
                shutil.copy2(path, path + ".bak")
            os.replace(tmp, path)
            rows = max(0, blob.count(b"\n") - 1)
            out[div] = (rows, True, "ok")
            progress(f"Results: {div} updated ({rows} rows).")
        except Exception as exc:
            out[div] = (0, False, str(exc))
            progress(f"Results: {div} failed ({exc}) - keeping existing file.")
        time.sleep(0.4)
    state.reload()
    return out


# ---------------------------------------------------------------------------
# 2. Fixtures - football-data.co.uk primary, ESPN fallback (see fixtures_fetch)
# ---------------------------------------------------------------------------
def refresh_fixtures(state, progress=lambda m: None, delay=0.0):
    """Fetch upcoming fixtures and write _upcoming_fixtures.csv.
    Returns (rows_written, skipped_unresolved)."""
    from . import fixtures_fetch
    rows, skipped = fixtures_fetch.fetch_upcoming(state, progress)
    if not rows:
        raise RuntimeError("No upcoming fixtures came back from football-data.co.uk or ESPN.")
    fixtures_fetch.write_fixtures(state, rows)
    progress(f"Fixtures: wrote {len(rows)} upcoming fixtures ({skipped} unresolved names skipped).")
    return len(rows), skipped


# ---------------------------------------------------------------------------
# 3. Odds (The Odds API, credit-guarded)
# ---------------------------------------------------------------------------
def refresh_odds(state, progress=lambda m: None, markets="h2h"):
    """Price the fixture file from The Odds API. Returns a summary dict.

    Credit guard: the provider reports x-requests-used cumulatively; we
    refuse a refresh when the cached usage is within one full refresh of
    the monthly budget in Settings (default 500), rather than finding out
    from a 429 mid-run with half the leagues priced."""
    key = oddsfeed.key_chain(state.settings)
    if not key:
        return {"ok": False, "message": "No Odds API key set (Settings -> API keys, or LICER_ODDS_API_KEY in .env)."}
    budget = int(state.settings.get("odds_monthly_budget") or 500)
    cache = oddsfeed.load_cache(state.data_dir)
    used = int(cache.get("fetched") or 0)
    divs = [d for d in oddsfeed.SPORT_KEYS if d in state.leagues()]
    cost = len(divs) * len(markets.split(","))
    if used + cost > budget:
        return {"ok": False, "message": f"Odds budget guard: {used} of {budget} monthly credits used; "
                                        f"a refresh costs ~{cost}. Skipped - raise the budget in Settings if intended."}
    progress(f"Odds: fetching {markets} for {len(divs)} leagues (~{cost} credits)...")
    prices, used_now, unknown = oddsfeed.fetch_markets(
        key, divs=divs or None, region="uk", markets=markets)
    path = os.path.join(state.data_dir, FIXTURES_FILE)
    if not os.path.exists(path):
        return {"ok": False, "message": "No fixture file yet - run fixtures first."}
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        return {"ok": False, "message": "Fixture file is empty."}
    cols = (("1", "AvgCH"), ("X", "AvgCD"), ("2", "AvgCA"),
            ("O2.5", "AvgC>2.5"), ("U2.5", "AvgC<2.5"))
    fields = list(rows[0].keys())
    for _, c in cols:
        if c not in fields:
            fields.append(c)
    hit = 0
    for row in rows:
        k = (row.get("Div", ""), dataio._fold(row.get("HomeTeam", "")),
             dataio._fold(row.get("AwayTeam", "")))
        p = prices.get(k)
        if not p:
            for _, c in cols:
                row[c] = ""
            continue
        hit += 1
        for mkt, c in cols:
            row[c] = p.get(mkt, "")
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)
    oddsfeed.save_cache(state.data_dir, {
        "fetched": used_now or used, "markets": markets,
        "priced": hit, "unpriced": len(rows) - hit,
        "at": datetime.datetime.now().isoformat(timespec="seconds")})
    msg = f"Odds: priced {hit}/{len(rows)} fixtures. Credits used this month: {used_now or used}."
    if unknown:
        msg += f" Not listed by provider: {', '.join(unknown)}."
    progress(msg)
    return {"ok": True, "priced": hit, "total": len(rows), "message": msg}


# ---------------------------------------------------------------------------
# Combo
# ---------------------------------------------------------------------------
def refresh_all(state, progress=lambda m: None, odds=True):
    """Results -> fixtures -> odds -> reload -> auto-settle. Returns a
    human-readable summary (also streamed via progress)."""
    lines = []
    def say(m):
        lines.append(m)
        progress(m)

    res = refresh_results(state, say)
    ok_res = sum(1 for v in res.values() if v[1])
    say(f"Results: {ok_res}/{len(res)} leagues refreshed.")
    try:
        n_fix, skipped = refresh_fixtures(state, say)
    except Exception as exc:
        say(f"Fixtures failed: {exc}")
        n_fix = 0
    odds_msg = "Odds skipped."
    if odds:
        try:
            r = refresh_odds(state, say)
            odds_msg = r["message"]
        except Exception as exc:
            odds_msg = f"Odds failed: {exc}"
            say(odds_msg)
    state.reload()
    settled = state.history.auto_settle(state.played)
    if settled:
        say(f"Auto-settled {settled} tracked prediction(s) with the new results.")
    say("Refresh complete. Reloaded data in the app.")
    return {"results_ok": ok_res, "results_total": len(res),
            "fixtures": n_fix, "odds": odds_msg, "settled": settled,
            "lines": lines}
