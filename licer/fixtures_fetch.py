"""Upcoming fixtures for the v1.1 refresh pipeline.

Primary source: football-data.co.uk's fixtures.csv (one file, every
division, and - unlike when tools/fetch_fixtures.py was written - it now
serves real upcoming matches WITH Bet365 prices). Fallback for divisions
it does not cover (Champions League) and empty divisions: ESPN's public
scoreboard JSON (site.api.espn.com, no key).

Rows are written in the app's own layout with team names resolved onto the
football-data.co.uk names the model knows; unresolvable fixtures are
skipped and counted, never guessed.
"""
import csv
import datetime
import json
import os
import urllib.request

from . import dataio
from .config import FIXTURES_FILE, LEAGUES

UA = {"User-Agent": "LiCeR-720+/1.1 (personal football analysis tool)"}
FIXTURES_URL = "https://www.football-data.co.uk/fixtures.csv"
RESULTS_URL = "https://www.football-data.co.uk/mmz4281/{code}/{div}.csv"

ESPN_SLUGS = {
    "E0": "eng.1", "SP1": "esp.1", "I1": "ita.1", "D1": "ger.1",
    "F1": "fra.1", "SC0": "sco.1", "T1": "tur.1", "B1": "bel.1",
    "P1": "por.1", "N1": "ned.1", "CL": "uefa.champions",
    # v1.2 additions (verified live slugs)
    "UEL": "uefa.europa", "UECL": "uefa.europa.conf",
    "LC": "eng.league_cup", "FAC": "eng.fa",
    "CR": "esp.copa_del_rey", "CI": "ita.coppa_italia",
    "DFB": "ger.dfb_pokal", "CF": "fra.coupe_de_france",
    "E1": "eng.2", "E2": "eng.3", "E3": "eng.4",
    "SP2": "esp.2", "I2": "ita.2", "D2": "ger.2", "F2": "fra.2",
    "SC1": "sco.2", "G1": "gre.1",
}

FIELDS = ["Div", "Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG",
          "FTR", "B365H", "B365D", "B365A", "B365>2.5", "B365<2.5",
          "AvgH", "AvgD", "AvgA", "AvgCH", "AvgCD", "AvgCA",
          "AvgC>2.5", "AvgC<2.5"]


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _resolve(name, known, all_known):
    if not name:
        return None
    for pool in (known, all_known):
        hit = dataio.resolve_team(name, pool)
        if hit:
            return hit
        target = set(dataio._fold(name).split())
        if not target:
            continue
        for cand in pool:
            cw = set(dataio._fold(cand).split())
            if cw and cw != target and cw <= target:
                return cand
    return None


def _fixtures_from_football_data(state, progress):
    """All upcoming rows from football-data.co.uk/fixtures.csv -> {div: [row]}."""
    blob = _get(FIXTURES_URL)
    text = blob.decode("utf-8-sig", "replace")
    rows = list(csv.DictReader(text.splitlines()))
    today = datetime.date.today()
    by_div = {}
    skipped = 0
    all_known = [t for d in state.leagues() for t in state.teams(d)]
    for r in rows:
        div = (r.get("Div") or "").strip()
        if div not in LEAGUES or div not in state.leagues():
            continue
        raw_date = (r.get("Date") or "").strip()
        try:
            d = datetime.datetime.strptime(raw_date, "%d/%m/%Y").date()
        except ValueError:
            continue
        if d < today:
            continue
        known = list(state.teams(div))
        home = _resolve(r.get("HomeTeam") or "", known, all_known)
        away = _resolve(r.get("AwayTeam") or "", known, all_known)
        if not home or not away or home == away:
            skipped += 1
            continue
        out = {f: "" for f in FIELDS}
        out.update({"Div": div, "Date": raw_date,
                    "Time": (r.get("Time") or "").strip(),
                    "HomeTeam": home, "AwayTeam": away})
        for src, dst in (("B365H", "B365H"), ("B365D", "B365D"), ("B365A", "B365A"),
                         ("B365>2.5", "B365>2.5"), ("B365<2.5", "B365<2.5")):
            if (r.get(src) or "").strip():
                out[dst] = r[src].strip()
        by_div.setdefault(div, []).append(out)
    progress(f"Fixtures: football-data.co.uk gave {sum(len(v) for v in by_div.values())} "
             f"upcoming across {len(by_div)} leagues ({skipped} names unresolved).")
    return by_div, skipped


def _fixtures_from_espn(state, div, progress):
    slug = ESPN_SLUGS.get(div)
    if not slug:
        return []
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
    try:
        data = json.loads(_get(url).decode("utf-8"))
    except Exception as exc:
        progress(f"Fixtures: ESPN {div} failed ({exc}).")
        return []
    known = list(state.teams(div))
    all_known = [t for d in state.leagues() for t in state.teams(d)]
    rows = []
    for ev in data.get("events") or []:
        comps = (ev.get("competitions") or [{}])[0].get("competitors") or []
        sides = {}
        for c in comps:
            nm = ((c.get("team") or {}).get("displayName") or "").strip()
            sides[c.get("homeAway")] = nm
        home = _resolve(sides.get("home") or "", known, all_known)
        away = _resolve(sides.get("away") or "", known, all_known)
        if not home or not away or home == away:
            continue
        try:
            when = datetime.datetime.fromisoformat(
                (ev.get("date") or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        # ESPN's scoreboard also returns the competition's recent results;
        # those are played matches, not upcoming fixtures.
        if when.date() < datetime.date.today():
            continue
        out = {f: "" for f in FIELDS}
        out.update({"Div": div, "Date": when.strftime("%d/%m/%Y"),
                    "Time": when.strftime("%H:%M"),
                    "HomeTeam": home, "AwayTeam": away})
        rows.append(out)
    return rows


def fetch_upcoming(state, progress=lambda m: None):
    """(rows, skipped) - football-data first, ESPN fills empty divisions."""
    by_div, skipped = _fixtures_from_football_data(state, progress)
    for div in state.leagues():
        if by_div.get(div):
            continue
        extra = _fixtures_from_espn(state, div, progress)
        if extra:
            by_div[div] = extra
            progress(f"Fixtures: ESPN filled {div} ({LEAGUES.get(div, div)}) with {len(extra)}.")
    # Only today and later count as upcoming, whichever source supplied the row.
    today = datetime.date.today()
    def _upcoming(r):
        try:
            return datetime.datetime.strptime(r["Date"], "%d/%m/%Y").date() >= today
        except ValueError:
            return False
    rows = [r for v in by_div.values() for r in v if _upcoming(r)]
    rows.sort(key=lambda r: (r["Date"], r["Div"], r["Time"]))
    # sort by real date, not the dd/mm/yyyy string
    def _key(r):
        try:
            d = datetime.datetime.strptime(r["Date"], "%d/%m/%Y").date()
        except ValueError:
            d = datetime.date.max
        return (d, r["Time"], r["Div"])
    rows.sort(key=_key)
    return rows, skipped


def write_fixtures(state, rows):
    path = os.path.join(state.data_dir, FIXTURES_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    os.replace(tmp, path)
    return path
