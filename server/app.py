"""
HTTP layer over the LiCeR engine.

The engine in the licer/ package is unchanged and unaware of this file: it
still does all the statistics, the SQLite ledger, the passkey hashing and the
OpenRouter calls. This module only turns those calls into JSON, and serves the
crest images.

Security posture, because this turns a closed desktop process into a listening
socket:

  * bound to 127.0.0.1 only (see __main__ / the launcher), so nothing off this
    machine can reach it;
  * every route except /api/health and /api/lock/* requires a session token that
    is only handed out after the passkey is verified, so a random web page
    cannot walk the endpoints even if it can reach localhost;
  * the token is a random 32-byte value compared with hmac.compare_digest, and it
    is never accepted from a query string, only from a header or a cookie;
  * the passkey hash, the OpenRouter key and the API-Football key are never
    returned by any endpoint. The UI only ever sees booleans.
"""
import json
import os
import re
import secrets
import sys
import time
from datetime import datetime, timedelta
from functools import partial

# Running `python server/app.py` puts server/ on the path, not the project root,
# so `import licer` would fail. Put both on it so this works whether it is
# started as a script or with `python -m server.app`.
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from licer import ai as ai_mod
from licer import dataio
from licer import oddsfeed
from licer import slipbook
from licer.appstate import AppState
from licer.config import (ASSETS_DIR, BASE_DIR, CRESTS_DIR, DATA_DIR, LEAGUES,
                            LEAGUE_DIR, LEAGUE_MANIFEST)
from licer.history import STATUSES
from licer.live import LiveMonitor

try:
    from . import dotenv          # started with `python -m server.app`
except ImportError:               # started with `python server/app.py`
    import dotenv

# Loaded once at import, before anything reads a key. A real environment
# variable wins over the file, so exporting a key in a terminal overrides .env.
ENV_FILE = os.path.join(BASE_DIR, ".env")
_ENV = dotenv.load(ENV_FILE)

# -- session handling -------------------------------------------------------
#
# Sessions are saved to disk so that restarting the engine does not bounce you
# back to the passkey screen. This matters more than it sounds: adding a live
# API key, or anything else that needs a restart, previously cost a re-type, and
# on a wrong guess at the passkey the app looks broken rather than merely locked.
#
# The file holds live session tokens, so it is treated as a secret: written
# through a temporary file and renamed into place, never committed, and capped
# so a long-running machine cannot accumulate unbounded entries.
SESSION_TTL = timedelta(hours=12)
MAX_SESSIONS = 20          # enough for a few browsers, not unbounded growth
_sessions = {}            # token -> expiry timestamp
_loaded_paths = set()     # session files already read into _sessions


def _session_file(state=None):
    base = (getattr(state, "data_dir", None) if state is not None else None)
    return os.path.join(base or BASE_DIR, "sessions.json")


def _prune(now=None):
    now = now or time.time()
    for k in [k for k, v in _sessions.items() if v < now]:
        _sessions.pop(k, None)
    # Drop the oldest first if somehow there are more than we keep.
    if len(_sessions) > MAX_SESSIONS:
        for k, _ in sorted(_sessions.items(), key=lambda kv: kv[1])[
                :len(_sessions) - MAX_SESSIONS]:
            _sessions.pop(k, None)


def _ensure_loaded(path):
    """Read the session file into memory, once per path.

    Every write goes through here first. That is not tidiness, it is the whole
    point: _save_sessions writes what is in memory, so writing before reading
    would replace a file holding three sessions with a file holding only the one
    just issued, silently logging everybody else out. Reading before writing is
    what stops that.
    """
    if path in _loaded_paths:
        return
    _loaded_paths.add(path)
    try:
        with open(path, encoding="utf-8") as fh:
            saved = json.load(fh)
    except (OSError, ValueError):
        # No file yet, or one we cannot read. Neither is worth raising: the
        # worst outcome is being asked for the passkey again, which is exactly
        # what happened before sessions were saved at all.
        return
    if not isinstance(saved, dict):
        return
    now = time.time()
    for token, exp in saved.items():
        if isinstance(token, str) and isinstance(exp, (int, float)) and exp > now:
            _sessions[token] = exp


def _save_sessions(path):
    _ensure_loaded(path)     # never overwrite sessions we have not read yet
    _prune()
    tmp = f"{path}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(_sessions, fh)
        os.replace(tmp, path)      # atomic: a crash cannot leave half a file
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def new_session(state=None):
    path = _session_file(state)
    _ensure_loaded(path)          # keep the sessions already on disk
    _prune()
    token = secrets.token_urlsafe(32)
    _sessions[token] = time.time() + SESSION_TTL.total_seconds()
    _save_sessions(path)
    return token


def valid_session(token, state=None):
    if not token:
        return False
    path = _session_file(state)
    _ensure_loaded(path)
    exp = _sessions.get(token)
    if exp and exp > time.time():
        return True
    if exp:
        # Expired while running: take it off disk so it cannot linger and be
        # picked up again by a later restart.
        _sessions.pop(token, None)
        _save_sessions(path)
    return False


def drop_session(token, state=None):
    path = _session_file(state)
    _ensure_loaded(path)          # otherwise logout is a no-op after a restart
    if token in _sessions:
        _sessions.pop(token, None)
        _save_sessions(path)


# -- app --------------------------------------------------------------------
# Live statistics, reduced to the rows the page draws. The order is the order a
# scoreboard reads in, and the labels are the ones used on the live page rather
# than whatever the provider happens to call them.
#
# Offsides are here because this provider reports them in play. They are NOT
# available historically - no football-data.co.uk file carries the column - which
# is why there is no offsides market anywhere in the model. A live number and a
# modelled market are different things and only one of them can be honest.
LIVE_STAT_ROWS = (
    ("possession", ("ball possession", "possession"), "%"),
    ("shots", ("total shots", "shots total", "shots"), ""),
    ("onTarget", ("shots on goal", "shots on target", "on target"), ""),
    ("offTarget", ("shots off goal", "off target", "blocked shots"), ""),
    # "corner kicks", not "corners". find_stat matches on substrings, so "corners"
    # does NOT match "corner kicks" and the row silently disappears. Found by
    # checking against the live provider: every stub in this repo had used
    # {"type": "Corners"}, which is exactly the label the provider never uses.
    ("corners", ("corners", "corner kicks"), ""),
    ("fouls", ("fouls",), ""),
    ("offsides", ("offsides", "offside"), ""),
    ("yellow", ("yellow cards", "yellow"), ""),
    ("red", ("red cards", "red"), ""),
    ("saves", ("goalkeeper saves", "saves"), ""),
)


def _live_stat_rows(stats_by_team, fixture):
    """One row per statistic: [label, home value, away value].

    Values arrive as strings, sometimes "55%" or None. Nones are kept as None
    rather than turned into 0, because "the provider did not report this" and
    "zero fouls" are different facts and the page should not claim the second
    when it only knows the first.
    """
    if not stats_by_team:
        return []
    home = fixture.get("home") or ""
    away = fixture.get("away") or ""
    from licer.live import find_stat

    h_stats = stats_by_team.get(home) or {}
    a_stats = stats_by_team.get(away) or {}
    if not h_stats or not a_stats:
        return []

    def num(v):
        if v is None:
            return None
        if isinstance(v, (int, float)):
            return v
        s = str(v).strip().replace("%", "")
        try:
            return int(s)
        except ValueError:
            try:
                return float(s)
            except ValueError:
                return None

    rows = []
    for key, names, suffix in LIVE_STAT_ROWS:
        hv, av = num(find_stat(h_stats, *names)), num(find_stat(a_stats, *names))
        if hv is None and av is None:
            continue
        rows.append({"key": key, "label": LIVE_STAT_LABELS.get(key, key),
                     "home": hv, "away": av, "suffix": suffix})
    return rows


LIVE_STAT_LABELS = {
    "possession": "Possession",
    "shots": "Shots",
    "onTarget": "On target",
    "offTarget": "Off target",
    "corners": "Corners",
    "fouls": "Fouls",
    "offsides": "Offsides",
    "yellow": "Yellow cards",
    "red": "Red cards",
    "saves": "Saves",
}


def create_app(state=None, allow_live=True):
    """Build the ASGI app. `state` is injectable so tests can supply a throwaway
    database and settings file instead of touching the real ones."""
    st = state or AppState()
    app = FastAPI(title="LiCeR-720+", version="2.0", docs_url=None, redoc_url=None)
    app.state.licer = st
    app.state.ai = ai_mod.AIService(st)
    app.state.live = LiveMonitor(st)
    app.state.allow_live = allow_live
    # Walk-forward scorecards, keyed by (div, days, limit). Expensive enough to
    # cache: refitting a league's model is the slow part, and the answer cannot
    # change until new results are loaded.
    app.state.scorecards = {}
    # What the Daily Tips panel has handed out, and whether it paid.
    app.state.slipbook = slipbook.SlipHistory(st.data_dir)
    # Live team statistics, keyed by (fixture id, match stage). The free plan
    # allows 100 requests a day and the detail costs one per match, so a stage is
    # fetched once and reused rather than re-spent on every page refresh.
    app.state.live_stats = {}

    # The Next.js dev server runs on a different port, so the browser needs
    # CORS for it. In production the app is served same-origin and this is inert.
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Licer-Token"],
    )

    def require(licer_token: str = Header(default="", alias="X-Licer-Token"),
                token_cookie: str = Cookie(default="", alias="licer_token")) -> None:
        if not valid_session(licer_token or token_cookie, st):
            raise HTTPException(status_code=401, detail="Locked. Enter the passkey.")

    auth = [Depends(require)]

    # ------------------------------------------------------------------
    # lock
    # ------------------------------------------------------------------
    class PasskeyIn(BaseModel):
        passkey: str = Field(min_length=1, max_length=200)

    @app.post("/api/lock/verify")
    def lock_verify(body: PasskeyIn, response: JSONResponse):
        ok, msg = st.lock.verify(body.passkey)
        if not ok:
            raise HTTPException(status_code=401, detail=msg)
        token = new_session(st)
        response.set_cookie("licer_token", token, httponly=True, samesite="strict",
                            max_age=int(SESSION_TTL.total_seconds()))
        return {"ok": True, "token": token}

    @app.post("/api/lock/set")
    def lock_set(body: PasskeyIn):
        """Create the first passkey. Only allowed while none exists, so this can
        never be used to take over an app that is already set up."""
        if st.lock.has_passkey():
            raise HTTPException(status_code=409,
                                detail="A passkey already exists. Use the change form instead.")
        if len(body.passkey) < 4:
            raise HTTPException(status_code=400, detail="Use at least 4 characters.")
        st.lock.set_passkey(body.passkey)
        token = new_session(st)
        return {"ok": True, "token": token}

    @app.post("/api/lock/change")
    def lock_change(body: PasskeyIn, old: str, new: str, _=None):
        if not valid_session(old, st):
            raise HTTPException(status_code=401, detail="Locked. Enter the passkey.")
        if len(new) < 4:
            raise HTTPException(status_code=400, detail="New passkey must be at least 4 characters.")
        ok, msg = st.lock.change_passkey(body.passkey, new)
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"ok": True}

    @app.get("/api/lock/status")
    def lock_status():
        return {"hasPasskey": st.lock.has_passkey(),
                "secondsLocked": st.lock.seconds_locked()}

    @app.post("/api/lock/logout")
    def lock_logout(licer_token: str = Header(default="", alias="X-Licer-Token"),
                    token_cookie: str = Cookie(default="", alias="licer_token")):
        # Both, not just the cookie. It read the cookie only, so a caller
        # authenticating with the X-Licer-Token header got a cheerful "logged
        # out" while the token stayed valid - and stayed valid on disk after the
        # next restart, which is the worst kind of logout.
        drop_session(licer_token or token_cookie, st)
        return {"ok": True}

    # ------------------------------------------------------------------
    # reference data
    # ------------------------------------------------------------------
    @app.get("/api/health")
    def health():
        return {"ok": True, "leagues": len(st.leagues()),
                "matches": len(st.played)}

    @app.get("/api/leagues", dependencies=auth)
    def leagues():
        # `matches` is how many results are in the historical database, which is
        # NOT how many games a slip could be built from - the two differ by
        # three orders of magnitude and confusing them would be plainly wrong.
        # `upcoming` is the count the Daily Tips competition picker shows beside
        # each button, because that is the number that decides whether picking
        # this competition can produce a slip at all.
        upcoming = {}
        for f in st.fixtures:
            upcoming[f.div] = upcoming.get(f.div, 0) + 1
        return [{"div": d, "name": st.league_name(d),
                 "last": str(st.last_date(d) or ""),
                 "matches": len(st.by_div.get(d, [])),
                 "upcoming": upcoming.get(d, 0),
                 "cup": d in ("CL",)} for d in st.leagues()]

    @app.get("/api/teams", dependencies=auth)
    def teams(div: str = Query(...)):
        if div not in st.by_div:
            raise HTTPException(status_code=404, detail="Unknown league.")
        return {"teams": st.teams(div), "fixtures": [_fixture(f) for f in st.fixtures_for(div)]}

    @app.get("/api/fixtures", dependencies=auth)
    def fixtures(div: str = Query(default="")):
        return [_fixture(f) for f in st.fixtures_for(div or None)][:60]

    @app.get("/api/tips", dependencies=auth)
    def tips(div: str = Query(default=""),
             targets: str = Query(default=""),
             days: int = Query(default=0, ge=0, le=60),
             min_odds: float = Query(default=0.0, ge=0.0, le=100.0)):
        """Daily Tips: one slip per target TOTAL price, built from upcoming matches.

        `targets` is a comma-separated list of total prices, so `targets=10,20,2000`
        asks for a 10-odds, a 20-odds and a 2000-odds slip. Left empty it uses
        the app's own set. Each slip is built to its price AND to a range of leg
        counts - 10 is 9-11 matches, 20 is 14-17, 2000 is 28 to 38 - spread
        across competitions, with one selection per match. A target the fixture
        list cannot reach is left out rather than padded, and `missing` says which.

        `days` caps how far ahead the fixtures may be: 3 means "the next three
        days", 0 means everything currently on the calendar. They are different
        products. A slip built from the whole list drags in matches a week out
        that will have moved on before half of it is played; a slip built for the
        next three days settles soon and can be checked against results while it
        still matters.

        `min_odds` is a floor on a leg's price. It normally stays unset: the floor
        is derived from the target and the leg count, because a fixed one quietly
        caps how long a slip can be.

        The fetched fixtures carry no bookmaker price, so the odds shown are the
        model's FAIR odds (1 / probability) and `priced` is false on every leg.
        That is reported rather than hidden: a fair price is what a selection is
        worth if the model is right, not what a bookmaker pays.
        """
        from licer.slips import (DEFAULT_TARGETS, _by_match, build_tips, candidate_legs,
                        shape_for)
        if targets.strip():
            try:
                wanted = [float(x) for x in targets.split(",") if x.strip()]
            except ValueError:
                raise HTTPException(status_code=400,
                                    detail="targets must be numbers, e.g. 10,20,2000")
            if any(t < 1.0 for t in wanted):
                raise HTTPException(
                    status_code=400,
                    detail="targets must be prices of at least 1.0")
        else:
            wanted = list(DEFAULT_TARGETS)
        built = build_tips(st, targets=wanted, div=div or None,
                           min_odds=min_odds if min_odds > 1.0 else None,
                           horizon_days=days or None)
        got = [s.target for s in built]

        # Write down what was handed out, then score everything remembered.
        # Recording is what makes the later tick possible at all: the panel
        # rebuilds every few minutes, so without this the slip you looked at
        # would not exist by the time its matches were played.
        book = app.state.slipbook
        for s in built:
            book.record(s)
        book.settle(st.by_div)

        return {
            "slips": [s.to_dict() for s in built],
            "targets": wanted,
            "missing": [
                # Say WHY a target was missed, not just that it was. A 2000-odds
                # slip needs 34 distinct matches and the free fixture feed gave
                # 20, which is a completely different problem from "these legs
                # do not combine to that price" - and only one of them is fixed
                # by fetching more fixtures.
                {
                    "target": t,
                    "minLegs": shape_for(t)[0],
                    "matchesAvailable": len(_by_match(candidate_legs(
                        st, div=div or None))),
                }
                for t in wanted if t not in got
            ],
            "fixtures": len(st.fixtures_for(div or None)),
            "min_odds": min_odds,
            "priced": any(l.priced for s in built for l in s.legs),
            "history": book.for_display(40),
            "historySummary": book.summary(),
            "note": ("No bookmaker prices are loaded, so these are the model's "
                     "fair odds (1 / probability). Add a price on the "
                     "Predictions page and priced legs are used instead."),
        }

    @app.get("/api/slips", dependencies=auth)
    def slips(div: str = Query(default=""),
              sizes: str = Query(default="5,18,30"),
              min_odds: float = Query(default=0.0, ge=0.0, le=100.0)):
        """Bet slips by LEG COUNT, as opposed to /api/tips which builds to a total
        price. Kept because tests/test_slips.py exercises the count-based path
        directly and a size there is not expressible as a price target.
        """
        from licer.slips import MIN_FAIR_ODDS, build_slips
        try:
            wanted = [int(x) for x in sizes.split(",") if x.strip()]
        except ValueError:
            raise HTTPException(status_code=400, detail="sizes must be 5,18,30")
        if not wanted:
            raise HTTPException(status_code=400, detail="No slip sizes given.")
        if min_odds <= 1.0:
            min_odds = MIN_FAIR_ODDS
        built = build_slips(st, sizes=wanted, div=div or None, min_odds=min_odds)
        return {
            "slips": [s.to_dict() for s in built],
            "requested": wanted,
            "fixtures": len(st.fixtures_for(div or None)),
            "min_odds": min_odds,
            "priced": any(l.priced for s in built for l in s.legs),
            "note": ("No bookmaker prices are loaded, so these are the model's "
                     "fair odds (1 / probability). Add a price on the "
                     "Predictions page and priced legs are used instead."),
        }

    # ------------------------------------------------------------------
    # the model
    # ------------------------------------------------------------------
    @app.get("/api/predict", dependencies=auth)
    def predict(div: str, home: str, away: str, date: str = ""):
        if div not in st.by_div:
            raise HTTPException(status_code=404, detail="Unknown league.")
        if home == away:
            raise HTTPException(status_code=400, detail="Pick two different teams.")
        try:
            pred = st.predict(div, home, away)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not predict: {exc}")
        pred["matchDate"] = date
        return pred

    @app.get("/api/analysis", dependencies=auth)
    def analysis(div: str, home: str, away: str):
        model = st.model(div)
        ph, pa = st.team_profile(div, home), st.team_profile(div, away)
        att_h, def_h = model.strength(home)
        att_a, def_a = model.strength(away)
        return {
            "home": home, "away": away, "league": st.league_name(div),
            "profiles": {"home": ph, "away": pa},
            "ratings": {
                home: {"attack": att_h, "defence": def_h,
                       "played": model.matches_played(home)},
                away: {"attack": att_a, "defence": def_a,
                       "played": model.matches_played(away)},
            },
            "recent": {"home": st.recent_for_team(div, home, 8),
                       "away": st.recent_for_team(div, away, 8)},
            "h2h": st.h2h(div, home, away, 8),
        }

    @app.get("/api/table", dependencies=auth)
    def table(div: str):
        if div not in st.by_div:
            raise HTTPException(status_code=404, detail="Unknown league.")
        rows = st.table(div)
        for r in rows:
            r["crest"] = dataio.resolve_team(r["team"], st.teams(div)) and r["team"]
        return {"league": st.league_name(div), "rows": rows, "cup": div in ("CL",)}

    @app.get("/api/results", dependencies=auth)
    def results(div: str = Query(default=""), n: int = 20):
        src = st.by_div.get(div) or st.played
        out = list(reversed(src[-n:]))
        return [{"date": m.date.isoformat(), "home": m.home, "away": m.away,
                 "hg": m.fthg, "ag": m.ftag} for m in out]

    @app.get("/api/odds-board", dependencies=auth)
    def odds_board(div: str = Query(default=""), today: str = Query(default="")):
        """Every UPCOMING match with the model's price on each market.

        This is the All Matches page: the full list rather than a chosen slip, so
        a slip can be put together by hand and compared against the suggested one.

        The odds are the model's fair odds (1 / probability) unless a real price
        is loaded, in which case that is used and `priced` is true on the leg.
        Every market the league's data supports is included - corners and cards
        for the leagues that carry those columns, not for the ones that do not.
        """
        import datetime as _dt
        from licer.slips import candidate_legs
        cutoff = today or _dt.date.today().isoformat()
        try:
            legs = candidate_legs(st, div=div or None)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not build: {exc}")

        by_match = {}
        for l in legs:
            if l.date < cutoff:
                continue
            key = (l.div, l.home, l.away)
            entry = by_match.setdefault(key, {
                "div": l.div, "league": l.league, "date": l.date, "time": l.time,
                "home": l.home, "away": l.away, "markets": {},
            })
            entry["markets"].setdefault(l.group, []).append({
                # `code` is the market LINE - 1X2, OU2.5 - and several
                # selections share one, so `selection` is what identifies a
                # single row. Publishing only the code made every row in a
                # group collide on the same key.
                "code": l.code, "selection": l.selection, "label": l.label,
                "prob": round(l.prob, 4), "odds": round(l.odds, 3),
                "priced": l.priced, "edge": l.edge, "verdict": l.verdict,
            })

        out = []
        for e in by_match.values():
            for rows in e["markets"].values():
                rows.sort(key=lambda r: -r["prob"])
            best = max((r["prob"] for rows in e["markets"].values() for r in rows),
                       default=0.0)
            e["confidence"] = round(best, 4)
            e["total_odds"] = round(
                max((r["odds"] for rows in e["markets"].values() for r in rows),
                    default=0.0), 3)
            out.append(e)
        out.sort(key=lambda e: (e["date"], e["time"], e["div"]))
        return {"matches": out,
                "count": len(out),
                "priced": any(r["priced"] for e in out
                              for rows in e["markets"].values() for r in rows)}

    # ------------------------------------------------------------------
    # history / ledger
    # ------------------------------------------------------------------
    class BetIn(BaseModel):
        div: str
        league: str = ""
        home: str
        away: str
        matchDate: str = ""
        code: str
        group: str
        selection: str
        label: str = ""
        prob: float
        odds: float | None = None
        stake: float = 0.0

    @app.get("/api/history", dependencies=auth)
    def history(status: str = ""):
        return {"bets": st.history.all(status or None), "stats": st.history.stats()}

    @app.post("/api/history", dependencies=auth)
    def history_add(body: BetIn):
        bid = st.history.add(body.div, body.league, body.home, body.away,
                             body.matchDate, body.code, body.group, body.selection,
                             body.label, body.prob, body.odds, body.stake)
        return {"id": bid}

    class SettleIn(BaseModel):
        id: int
        status: str

    @app.post("/api/history/settle", dependencies=auth)
    def history_settle(body: SettleIn):
        if body.status not in STATUSES:
            raise HTTPException(status_code=400, detail="Unknown status.")
        st.history.settle(body.id, body.status)
        return {"ok": True}

    @app.post("/api/history/auto-settle", dependencies=auth)
    def history_auto_settle():
        return {"settled": st.history.auto_settle(st.played)}

    @app.delete("/api/history/{bid}", dependencies=auth)
    def history_delete(bid: int):
        st.history.delete(bid)
        return {"ok": True}

    # ------------------------------------------------------------------
    # model check / backtest
    # ------------------------------------------------------------------
    @app.get("/api/scorecard", dependencies=auth)
    async def scorecard(div: str = Query(default=""),
                        days: int = Query(default=30, ge=3, le=400),
                        limit: int = Query(default=60, ge=5, le=300)):
        """Finished matches with every prediction ticked or crossed.

        Walk-forward: the model is refitted as of each match's own date, so a
        pick is never marked using an answer that was in its training data.
        Genuinely slow - it refits a model per league per week - so it runs in a
        worker thread and caches for a few minutes. The identical walk is why
        these numbers can be lower than the live page suggests.
        """
        from licer.scorecard import run as run_scorecard
        key = (div, days, limit)
        cached = app.state.scorecards.get(key)
        now = time.time()
        if cached and now - cached[0] < 300:
            return cached[1]
        by_div = {div: st.by_div[div]} if div in st.by_div else st.by_div
        if not by_div:
            raise HTTPException(status_code=400, detail="No match data loaded.")
        try:
            res = await run_in_threadpool(
                partial(run_scorecard, by_div, days=days, limit=limit,
                        div_filter=div))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Scorecard failed: {exc}")
        app.state.scorecards[key] = (now, res)
        return res

    @app.get("/api/modelcheck", dependencies=auth)
    async def modelcheck(div: str = Query(default="")):
        from licer.backtest import plain_english, run_backtest
        # run_backtest wants a {div: [matches]} mapping, and it is genuinely
        # slow, so it runs in a worker thread to keep the event loop free.
        by_div = {div: st.by_div[div]} if div in st.by_div else st.by_div
        if not by_div:
            raise HTTPException(status_code=400, detail="No match data loaded.")
        try:
            res = await run_in_threadpool(partial(run_backtest, by_div, refit_days=14))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Backtest failed: {exc}")
        res["plainEnglish"] = plain_english(res)
        return res

    # ------------------------------------------------------------------
    # settings
    # ------------------------------------------------------------------
    @app.get("/api/settings", dependencies=auth)
    def settings_get():
        s = st.settings
        svc = app.state.ai
        return {
            "idleMinutes": int(s.get("idle_minutes", 10) or 0),
            "defaultStake": float(s.get("default_stake", 0.0) or 0.0),
            "darkMode": bool(s.get("dark_mode", True)),
            "leagues": {d: {"name": n, "loaded": bool(st.by_div.get(d))}
                        for d, n in LEAGUES.items()},
            "files": st.files,
            "problems": st.problems,
            "live": {
                "enabled": bool(s.get("live_enabled")),
                "configured": bool(_live_key(s)),
                "pollMinutes": int(s.get("live_poll_minutes", 3) or 3),
                "lastError": app.state.live.last_error,
            },
            # Bookmaker prices for UPCOMING fixtures. Kept apart from the live
            # feed because it answers a different question: the live feed says
            # what is happening now, this says what the market will pay for a
            # match that has not kicked off. Without it every slip leg quotes
            # the model's own fair price.
            "odds": {
                "configured": bool(oddsfeed.stored_key(s)),
                "divs": len(oddsfeed.SPORT_KEYS),
                "lastPriced": oddsfeed.load_cache(st.data_dir).get("priced"),
            },
            # note: no keys, no hashes - only whether they exist
            "ai": {
                "enabled": bool(s.get("ai_enabled", True)),
                "configured": bool(ai_mod.stored_key(s)),
                "keySource": ai_mod.key_source(s),
                "envFile": os.path.basename(ENV_FILE),
                "envFileFound": bool(_ENV),
                "model": svc.model(),
                "fallbackModel": svc.fallback(),
                "models": [{"id": a, "label": b} for a, b in _ai_models()],
                "webSearch": bool(s.get("ai_web_search", False)),
                "dailyBudget": svc.budget(),
                "usedToday": svc.used_today(),
            },
        }

    class SettingsIn(BaseModel):
        idleMinutes: int | None = None
        defaultStake: float | None = None
        darkMode: bool | None = None
        liveEnabled: bool | None = None
        livePollMinutes: int | None = None
        aiEnabled: bool | None = None
        aiModel: str | None = None
        aiFallbackModel: str | None = None
        aiWebSearch: bool | None = None
        aiDailyBudget: int | None = None

    @app.post("/api/settings", dependencies=auth)
    def settings_set(body: SettingsIn):
        # Secrets are deliberately not settable over HTTP: a browser should never
        # be able to write a key. They go in licer_settings.json by hand or via
        # the environment.
        pairs = {
            "idle_minutes": body.idleMinutes,
            "default_stake": body.defaultStake,
            "dark_mode": body.darkMode,
            "live_enabled": body.liveEnabled,
            "live_poll_minutes": body.livePollMinutes,
            "ai_enabled": body.aiEnabled,
            "ai_model": body.aiModel,
            "ai_fallback_model": body.aiFallbackModel,
            "ai_web_search": body.aiWebSearch,
            "ai_daily_budget": body.aiDailyBudget,
        }
        for k, v in pairs.items():
            if v is not None:
                st.set_setting(k, v)
        return settings_get.__wrapped__() if hasattr(settings_get, "__wrapped__") \
            else settings_get()

    class KeyIn(BaseModel):
        value: str = Field(max_length=300)

    @app.post("/api/settings/key/{which}", dependencies=auth)
    def settings_set_key(which: str, body: KeyIn):
        if which not in ("ai", "live"):
            raise HTTPException(status_code=400, detail="Unknown key.")
        st.set_setting("ai_api_key" if which == "ai" else "live_api_key", body.value.strip())
        return {"ok": True, "configured": bool(body.value.strip())}

    @app.post("/api/odds/key", dependencies=auth)
    def odds_key(body: KeyIn):
        """The bookmaker-prices key, stored the same way as the other two."""
        st.set_setting("odds_api_key", body.value.strip())
        return {"ok": True, "configured": bool(body.value.strip())}

    @app.post("/api/odds/check", dependencies=auth)
    def odds_check():
        """Which of the app's leagues the provider actually lists.

        Costs no credit, and exists because a mistyped sport key fails the
        quietest possible way: that league simply keeps fair prices while
        everything else works, which looks like a market with no odds rather
        than a typo.
        """
        key = oddsfeed.stored_key(st.settings)
        if not key:
            raise HTTPException(status_code=400, detail="No Odds API key set.")
        try:
            sports = oddsfeed.available_sports(key)
        except oddsfeed.OddsError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        rows = [{"div": d, "sport": k, "available": k in sports}
                for d, k in sorted(oddsfeed.SPORT_KEYS.items())]
        ok = [r for r in rows if r["available"]]
        return {"ok": len(ok) == len(rows), "rows": rows,
                "available": len(ok), "total": len(rows)}

    @app.post("/api/settings/reload", dependencies=auth)
    def settings_reload():
        st.reload()
        return {"ok": True, "files": st.files, "problems": st.problems}

    @app.get("/api/quota", dependencies=auth)
    def quota():
        return app.state.ai.refresh_quota()

    # ------------------------------------------------------------------
    # AI
    # ------------------------------------------------------------------
    class AiIn(BaseModel):
        div: str
        home: str
        away: str
        matchDate: str = ""
        force: bool = False

    @app.post("/api/ai/analyse", dependencies=auth)
    def ai_analyse(body: AiIn):
        svc = app.state.ai
        if not svc.enabled():
            raise HTTPException(status_code=400,
                                detail="No OpenRouter key set. Add one in licer_settings.json "
                                       "or set OPENROUTER_API_KEY.")
        try:
            pred = st.predict(body.div, body.home, body.away)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not predict: {exc}")
        try:
            payload, cached = svc.analyse(body.div, body.home, body.away,
                                          body.matchDate, pred, force=body.force)
        except ai_mod.AIError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"payload": payload, "cached": cached}

    @app.post("/api/ai/batch", dependencies=auth)
    def ai_batch(threshold: float = Query(default=0.80, ge=0.5, le=0.99),
                 date: str = Query(default=""),
                 groups: str = Query(default=""),
                 force: bool = Query(default=False)):
        """One AI call over every pick at or above a confidence threshold.

        The single-match panel analyses one fixture, which is the wrong shape
        for a day of slips: what matters across a set is correlation, because an
        accumulator pays only if every leg wins and two legs that move together
        are worth less than their probabilities suggest.

        Two sources, because the slips alone are not the whole picture:

          * no `groups` - the picks come from the slips actually handed out.
          * `groups` given - from every candidate leg in those markets instead.

        The second mode is the only way to see Shots, Shots on Target and
        Corners, and their absence from the slips is not a filter choice: the
        builder optimises for a target price, so it fills a slip with the
        shorter prices and those three never win a leg. Measured over a season
        they top out at about 79%, 81% and 67% confidence - Corners and Shots
        cannot clear an 80% cut at ANY threshold, because 79% and 67% are their
        ceilings. 384 Corners and 392 Shots legs were available and none were
        chosen.
        """
        svc = app.state.ai
        if not svc.enabled():
            raise HTTPException(status_code=400,
                                detail="No OpenRouter key set. Add one in licer_settings.json "
                                       "or set OPENROUTER_API_KEY.")
        from licer.slips import (DEFAULT_GROUPS, DEFAULT_TARGETS, KNOWN_GROUPS,
                                 build_tips, candidate_legs)
        wanted = [g.strip() for g in groups.split(",") if g.strip()]
        unknown = [g for g in wanted if g not in KNOWN_GROUPS]
        if unknown:
            raise HTTPException(status_code=400,
                                detail=f"Unknown market(s): {', '.join(unknown)}. "
                                       f"Choose from: {', '.join(KNOWN_GROUPS)}.")
        built, legs = [], None
        try:
            if wanted:
                legs = candidate_legs(st, groups=tuple(wanted), min_odds=1.0)
            else:
                built = build_tips(st, targets=list(DEFAULT_TARGETS), div=None)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not build picks: {exc}")

        seen, picks = set(), []
        source = legs if legs is not None else [l for s in built for l in s.legs]
        for leg in source:
            key = (leg.div, leg.home, leg.away, leg.code, leg.selection)
            if key in seen:
                continue
            seen.add(key)
            prob = getattr(leg, "prob", None)
            if prob is None or prob < threshold:
                continue
            picks.append({
                "div": leg.div,
                "league": getattr(leg, "league", "") or leg.div,
                "date": str(getattr(leg, "date", "") or ""),
                "home": leg.home,
                "away": leg.away,
                "market": getattr(leg, "group", "") or leg.code,
                "code": leg.code,
                "selection": leg.selection,
                "odds": round(float(leg.odds), 3),
                "modelProbability": round(float(prob), 4),
            })
        if not picks:
            return {"payload": None, "cached": False, "count": 0,
                    "threshold": threshold, "groups": wanted,
                    "message": (f"No pick reached {threshold:.0%} confidence, so "
                                f"there is nothing to analyse.")}
        picks.sort(key=lambda p: (-p["modelProbability"], p["home"]))

        # When the caller named the markets, take an even slice of EACH rather
        # than the 80 most confident overall. Sorted by probability, a combined
        # request threw Shots out entirely - it has the lowest ceiling of any
        # market (67%), so it always sits at the bottom - which is precisely the
        # market the caller had gone to the trouble of asking for by name.
        if wanted:
            LIMIT = 80
            per = max(1, LIMIT // len(wanted))
            by_market = {}
            for p in picks:
                by_market.setdefault(p["market"], []).append(p)
            balanced = []
            for market in wanted:
                balanced.extend(by_market.get(market, [])[:per])
            picks.sort(key=lambda p: (-p["modelProbability"], p["home"]))
            picks = balanced

        context = {
            "date": date or datetime.now().date().isoformat(),
            "threshold": threshold,
            "markets": wanted or list(DEFAULT_GROUPS),
            "source": ("every candidate leg in the chosen markets"
                       if wanted else "the legs actually on today's slips"),
            "count": len(picks),
            "slipsHandedOut": [s.target for s in built],
            "note": ("Model fair prices: these are 1/probability, not bookmaker "
                     "prices, because no bookmaker feed is loaded. The combined "
                     "probability of every leg landing is well under 1 - an "
                     "accumulator pays only if all of them do."),
            "picks": picks[:80],
        }
        try:
            payload, cached = svc.analyse_batch(context, force=force)
        except ai_mod.AIError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return {"payload": payload, "cached": cached, "count": len(picks),
                "shown": len(picks), "threshold": threshold,
                "groups": wanted, "source": context["source"],
                "available": len(seen),
                "picks": picks[:80]}

    @app.post("/api/ai/test", dependencies=auth)
    def ai_test():
        ok, msg = app.state.ai.test()
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"ok": True, "message": msg}

    # ------------------------------------------------------------------
    # live scores
    # ------------------------------------------------------------------
    @app.get("/api/live", dependencies=auth)
    def live():
        mon = app.state.live
        if app.state.allow_live and (st.settings.get("live_enabled")):
            mon.poll()
        return {"matches": mon.live_now, "lastError": mon.last_error,
                "lastChecked": str(mon.last_checked or "")}

    @app.post("/api/live/backfill", dependencies=auth)
    def live_backfill(date: str = Query(default=""),
                      odds: bool = Query(default=False)):
        """Record the results of matches already played on a date.

        One request for the whole day. This exists because a match that finished
        before the API key was configured is never recorded by the live poll -
        it only notices a fixture going FT while it is watching - so without
        this, adding a key mid-evening silently loses everything already played.
        """
        day = (date or datetime.now().date().isoformat()).strip()
        try:
            datetime.strptime(day, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400,
                                detail="Use a date like 2026-10-09.")
        # Prices cost a third request per match, so they are asked for rather
        # than assumed. 100 a day is plenty for one matchday.
        result = app.state.live.backfill_date(day, with_odds=odds)
        if not result.get("ok"):
            raise HTTPException(status_code=400, detail=result.get("message", ""))
        return result

    @app.post("/api/live/test", dependencies=auth)
    def live_test():
        """Does the key work, and what does it actually see?

        This is the question the Live Scores page could not answer on its own.
        With no key that page returns an empty list and an empty error, which
        reads exactly like a day with no football on - so there was no way to
        tell "switched off" from "nothing in play". This says which one it is,
        and reports how many of the matches coming back belong to the leagues
        this app follows, because "the key works but none of it is a league you
        have" is a third distinct answer worth naming.
        """
        ok, msg = app.state.live.test_connection()
        if not ok:
            raise HTTPException(status_code=400, detail=msg)
        return {"ok": True, "message": msg}

    @app.get("/api/live/stats", dependencies=auth)
    def live_stats(request: Request):
        """In-play team statistics for the matches currently being played.

        The scoreline and clock come free with one request for every live match
        at once. The DETAILED figures - shots, shots on target, corners, cards,
        possession, offsides - are a second request PER MATCH, and the free
        plan allows 100 requests a day. A matchday of live football at a three
        minute poll would spend the whole day's allowance on the scoreline
        alone, so the detail is fetched once per stage instead: at half-time and
        again at full-time. That is the honest version of this feature on a free
        key - the clock and score move every few minutes, the statistics refresh
        twice a match.

        Pass ?refresh=1 to force a refetch, at the cost of the daily allowance.
        """
        mon = app.state.live
        if not (app.state.allow_live and st.settings.get("live_enabled")):
            return {"matches": [], "lastError": mon.last_error,
                    "lastChecked": str(mon.last_checked or ""), "cached": 0,
                    "fetched": 0}
        mon.poll()
        cache = app.state.live_stats
        now = time.time()
        # query_params, not args: args is Flask. Starlette's Request has no
        # attribute called args, so that raised at runtime rather than at import.
        wanted = request.query_params.get("refresh") == "1"
        out, fetched, cached = [], 0, 0

        for fx in mon.live_now:
            fid = fx.get("id")
            stage = fx.get("status")
            if fid is None:
                continue
            key = (fid, stage)
            hit = cache.get(key)
            # 30 minutes is long enough that a page refresh does not re-spend the
            # allowance, and short enough that a reloaded stage is picked up.
            fresh = hit and now - hit[0] < 1800
            if fresh and not wanted:
                stats, cached = hit[1], cached + 1
            else:
                stats = mon.statistics_for(fid)
                if stats:
                    cache[key] = (now, stats)
                    fetched += 1
            out.append({**fx, "stats": _live_stat_rows(stats, fx)})

        return {"matches": out, "lastError": mon.last_error,
                "lastChecked": str(mon.last_checked or ""),
                "cached": cached, "fetched": fetched}

    # ------------------------------------------------------------------
    # images: crests and competition logos
    # ------------------------------------------------------------------
    # Scanned at startup rather than read from a saved file, so the manifest can
    # never disagree with what is actually in the folders. With ~200 crests this
    # is a few milliseconds and happens once.
    crest_dir = _scan_images(CRESTS_DIR)
    league_dir = _scan_images(LEAGUE_DIR)
    league_manifest = _read_json(LEAGUE_MANIFEST)

    @app.get("/manifest.json")
    def manifest():
        """Which images exist, and at what size.

        The browser fetches this once, then renders its own initials badge for
        any club that is missing instead of requesting it and eating a 404. With
        ~200 clubs that is the difference between 200 requests and 200.
        """
        return JSONResponse(
            {"crests": crest_dir, "leagues": {k: v for k, v in league_dir.items()},
             "leagueMeta": league_manifest},
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/crest/{name}")
    def crest(name: str):
        # The 128px derivative is what the interface actually draws, so that is
        # what gets sent. The 512px original is kept on disk for archiving and for
        # anyone who wants to print something.
        slug = dataio.crest_slug(name)
        if not slug or len(slug) > 60:
            raise HTTPException(status_code=400, detail="Bad crest name.")
        for folder, prefixes in ((os.path.join(CRESTS_DIR, "web"), (".png",)),
                                 (CRESTS_DIR, (".png", ".jpg", ".jpeg", ".webp"))):
            for ext in prefixes:
                p = os.path.join(folder, slug + ext)
                if os.path.exists(p):
                    # Crests do not change; let the browser keep them.
                    return FileResponse(p, headers={
                        "Cache-Control": "public, max-age=31536000, immutable"})
        # A miss should stay cheap: the browser caches it briefly so a page with
        # a few missing clubs does not re-ask on every visit.
        return JSONResponse({"detail": "No crest."}, status_code=404,
                            headers={"Cache-Control": "public, max-age=600"})

    @app.get("/league/{div}")
    def league_logo(div: str):
        if not re.fullmatch(r"[A-Za-z0-9_]+", div):
            raise HTTPException(status_code=400, detail="Bad league code.")
        p = os.path.join(LEAGUE_DIR, div + ".png")
        if os.path.exists(p):
            return FileResponse(p, headers={
                "Cache-Control": "public, max-age=604800"})
        return JSONResponse({"detail": "No logo."}, status_code=404,
                            headers={"Cache-Control": "public, max-age=600"})

    app.mount("/data", StaticFiles(directory=DATA_DIR), name="data")
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")
    return app


def _scan_images(folder):
    """slug -> {"w": int, "h": int} for every image in folder.

    Only the intrinsic size is read, from the file header, so this does not
    decode 200 PNGs just to answer a question about them.
    """
    out = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for n in sorted(names):
        stem, ext = os.path.splitext(n)
        if ext.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            continue
        w = h = None
        try:
            from PIL import Image
            with Image.open(os.path.join(folder, n)) as im:
                w, h = im.size
        except Exception:
            pass          # Pillow is a tools-only dependency; size is optional
        out[stem] = {"w": w, "h": h} if w else {}
    return out


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _fixture(f):
    return {"div": f.div, "date": f.date.isoformat(), "time": f.time,
            "home": f.home, "away": f.away}


def _live_key(settings):
    from licer.live import stored_key
    return stored_key(settings)


def _ai_models():
    from licer.config import AI_MODELS
    return AI_MODELS


app = None


def main():
    import argparse
    import uvicorn
    ap = argparse.ArgumentParser(description="LiCeR-720+ web server")
    ap.add_argument("--host", default=os.environ.get("LICER_HOST", "127.0.0.1"),
                    help="local only by default; changing this exposes your data")
    ap.add_argument("--port", type=int, default=int(os.environ.get("LICER_PORT", "8720")))
    ap.add_argument("--reload", action="store_true")
    args = ap.parse_args()
    if args.host not in ("127.0.0.1", "localhost"):
        print(f"WARNING: binding to {args.host} makes your bet history and settings "
              f"reachable off this machine. The passkey still protects them, but this "
              f"is not recommended.")
    app = create_app()
    if _ENV:
        # Report which keys were found, never their values. flush=True because
        # output is usually redirected to a log by the launcher, and a buffered
        # print would not show up until the process exits.
        found = [k for k in ("OPENROUTER_API_KEY", "LICER_API_FOOTBALL_KEY")
                 if dotenv.have(_ENV, k)]
        print(f"Loaded {os.path.basename(ENV_FILE)}: "
              + (", ".join(found) if found else "no API keys set"), flush=True)
    print(f"LiCeR-720+ API on http://{args.host}:{args.port}", flush=True)
    uvicorn.run(app, host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
