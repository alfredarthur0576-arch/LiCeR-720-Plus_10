"""
Optional live scores, via API-Football (api-sports.io / RapidAPI).

Off by default. Turn it on in Settings by pasting in your own free API key
from https://dashboard.api-football.com/register - the key never leaves
your PC, it is only saved to licer_settings.json on this computer.

This module only uses Python's own urllib, so no extra package install is
needed for it. Every call is wrapped so a bad key, no internet, or the daily
request limit being reached shows up as a plain message instead of freezing
or crashing the app.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from . import dataio

BASE = "https://v3.football.api-sports.io"
KEY_ENV = "LICER_API_FOOTBALL_KEY"

# Codes API-Football uses for a fixture's status.
FINISHED = {"FT", "AET", "PEN"}
IN_PLAY = {"1H", "HT", "2H", "ET", "P", "BT", "SUSP", "INT", "LIVE"}


class LiveError(Exception):
    """Anything that stops a live-scores request from succeeding."""


def key_chain(settings):
    """All API-Football keys configured, in order (environment, then
    Settings), each comma/whitespace-separated source split into a chain.
    server/app.py imports stored_key from here."""
    import re as _re
    chain = []
    for src in (os.environ.get(KEY_ENV), settings.get("live_api_key")):
        for k in _re.split(r"[,\s]+", src or ""):
            k = k.strip()
            if k and k not in chain:
                chain.append(k)
    return chain


def stored_key(settings):
    """First key in the chain (environment wins, as before)."""
    chain = key_chain(settings)
    return chain[0] if chain else ""


def _get(path, api_key, params=None, timeout=12):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-apisports-key": api_key})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise LiveError("Daily live-scores limit reached for your plan. It resumes tomorrow.")
        if exc.code in (401, 403):
            raise LiveError("The live-scores API key was rejected. Check it in Settings.")
        raise LiveError(f"Live-scores request failed (HTTP {exc.code}).")
    except urllib.error.URLError as exc:
        raise LiveError(f"Could not reach the live-scores service: {exc.reason}")
    except (TimeoutError, ValueError) as exc:
        raise LiveError(f"Live-scores request failed: {exc}")
    errors = data.get("errors")
    if errors:
        if isinstance(errors, dict):
            msg = "; ".join(str(v) for v in errors.values())
        elif isinstance(errors, list):
            msg = "; ".join(str(v) for v in errors)
        else:
            msg = str(errors)
        if msg:
            raise LiveError(f"Live-scores service said: {msg}")
    return data.get("response", [])


def fetch_live(api_key):
    """Every fixture currently in play, across every competition on the plan."""
    return _get("/fixtures", api_key, {"live": "all"})


def fetch_statistics(api_key, fixture_id):
    """Per-team live stats (shots, shots on target, corners, cards, possession),
    fetched on request for one match rather than in the background, since it
    is a second API call and the free plan has a daily limit."""
    return _get("/fixtures/statistics", api_key, {"fixture": fixture_id})


def parse_fixture(raw):
    try:
        fx = raw.get("fixture") or {}
        status = fx.get("status") or {}
        teams = raw.get("teams") or {}
        goals = raw.get("goals") or {}
        league = raw.get("league") or {}
        return {
            "id": fx.get("id"),
            "minute": status.get("elapsed"),
            "status": status.get("short"),
            "home": (teams.get("home") or {}).get("name"),
            "away": (teams.get("away") or {}).get("name"),
            "home_goals": goals.get("home"),
            "away_goals": goals.get("away"),
            "competition": league.get("name"),
            "date": fx.get("date"),
        }
    except Exception:
        return None


def parse_statistics(raw):
    """team name -> {stat name (lower-case) -> value}"""
    out = {}
    for block in raw or []:
        team = (block.get("team") or {}).get("name")
        if not team:
            continue
        stats = {}
        for row in block.get("statistics") or []:
            key = (row.get("type") or "").strip().lower()
            if key:
                stats[key] = row.get("value")
        out[team] = stats
    return out


def find_stat(stats, *names):
    """First matching stat by any of several possible label spellings
    (providers are not always consistent, e.g. 'Shots on Goal' vs
    'Shots on Target')."""
    for name in names:
        for key, val in stats.items():
            if name in key:
                return val
    return None


class LiveMonitor:
    """Polls for live matches in the person's own loaded leagues, and the
    moment one finishes, saves the result locally so it flows through the
    normal data pipeline (predictions, standings, history auto-settle) with
    no CSV download and no reload button."""

    def __init__(self, state):
        self.state = state
        self._tracked = {}     # fixture id -> last known status
        self.live_now = []     # fixtures currently in play, in the loaded leagues
        self.last_error = ""
        self.last_checked = None

    def _team_lookup(self):
        return {div: self.state.teams(div) for div in self.state.leagues()}

    def _match_to_league(self, home, away, lookup):
        for div, teams in lookup.items():
            h = dataio.resolve_team(home or "", teams)
            a = dataio.resolve_team(away or "", teams)
            if h and a:
                return div, h, a
        return None, None, None

    def poll(self):
        s = self.state.settings
        key = stored_key(s)
        if not s.get("live_enabled") or not key:
            return
        try:
            raw = fetch_live(key)
        except LiveError as exc:
            self.last_error = str(exc)
            return
        self.last_error = ""
        self.last_checked = datetime.now()
        lookup = self._team_lookup()
        live_now, newly_finished = [], []
        for item in raw:
            fx = parse_fixture(item)
            if not fx or fx["id"] is None:
                continue
            div, home, away = self._match_to_league(fx["home"], fx["away"], lookup)
            if not div:
                continue    # not one of the person's own leagues - ignore it
            fx["div"], fx["home"], fx["away"] = div, home, away
            prev = self._tracked.get(fx["id"])
            self._tracked[fx["id"]] = fx["status"]
            if fx["status"] in IN_PLAY:
                live_now.append(fx)
            if fx["status"] in FINISHED and prev not in FINISHED:
                newly_finished.append(fx)
        self.live_now = live_now
        for fx in newly_finished:
            self._save_result(fx)
        if newly_finished:
            self.state.reload()
            self.state.history.auto_settle(self.state.played)

    def _save_result(self, fx):
        if fx.get("home_goals") is None or fx.get("away_goals") is None:
            return
        try:
            d = datetime.fromisoformat((fx.get("date") or "").replace("Z", "+00:00")).date()
        except ValueError:
            d = datetime.now().date()
        m = dataio.Match(div=fx["div"], date=d, time="", home=fx["home"], away=fx["away"],
                         fthg=fx["home_goals"], ftag=fx["away_goals"])
        dataio.append_live_result(self.state.data_dir, m)

    def statistics_for(self, fixture_id):
        s = self.state.settings
        key = stored_key(s)
        if not key:
            return {}
        try:
            raw = fetch_statistics(key, fixture_id)
        except LiveError as exc:
            self.last_error = str(exc)
            return {}
        return parse_statistics(raw)

    def test_connection(self):
        """Used by the Settings page's 'Test connection' button."""
        key = stored_key(self.state.settings)
        if not key:
            return False, "No API key entered yet."
        try:
            raw = fetch_live(key)
        except LiveError as exc:
            return False, str(exc)
        lookup = self._team_lookup()
        matched = 0
        for item in raw:
            fx = parse_fixture(item)
            if fx and self._match_to_league(fx["home"], fx["away"], lookup)[0]:
                matched += 1
        if raw:
            return True, (f"Connected. {len(raw)} match(es) live worldwide right now, "
                          f"{matched} of them in your loaded leagues.")
        return True, ("Connected. No matches are live anywhere right now - try again "
                      "once a match in your leagues has kicked off.")
