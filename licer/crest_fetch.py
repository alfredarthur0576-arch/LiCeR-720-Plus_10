"""Fetch real club crests via API-Football (v1.1).

TheSportsDB's free key now returns 403 from many networks, so crests come
from the API-Football the user already has a key for: one /teams call per
league (season 2024 - the newest the free plan serves; club badges do not
change with seasons) lists every club with its logo id, and the logo PNGs
themselves are served keyless from media.api-sports.io. ~11 requests total
instead of one search per team.

Used by tools/fetch_crests_api.py and the Settings "Fetch crests" button.
Writes <slug>.png into CRESTS_DIR; returns a coverage report. Unmatched
teams are listed (their exact target filename) rather than guessed.
"""
import os
import time
import urllib.request

from . import dataio
from .config import CRESTS_DIR, LEAGUES

API = "https://v3.football.api-sports.io"
IMG = "https://media.api-sports.io/football/teams/{id}.png"

# This app's division -> API-Football league id.
API_LEAGUES = {
    "E0": 39, "SP1": 140, "I1": 135, "D1": 78, "F1": 61, "SC0": 179,
    "T1": 203, "B1": 144, "P1": 94, "N1": 88, "CL": 2,
}
SEASONS = (2024, 2023)  # free plan serves these; badges are season-stable


def _api_get(path, api_key, timeout=30):
    import json
    req = urllib.request.Request(API + path, headers={"x-apisports-key": api_key})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _download(url, dest, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "LiCeR-720+/1.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        blob = r.read()
    if not blob.startswith(b"\x89PNG"):
        raise ValueError("not a PNG")
    tmp = dest + ".tmp"
    with open(tmp, "wb") as f:
        f.write(blob)
    os.replace(tmp, dest)


def fetch_all_crests(state, api_key, progress=lambda m: None, delay=0.6):
    """Download every crest we can match. Returns (got, already, missing).

    missing: [(div, team, slug.png)] for the manual-fix list."""
    if not api_key:
        raise ValueError("No API-Football key set (Settings -> API keys). "
                         "Crests could be fetched with it in ~11 requests.")
    os.makedirs(CRESTS_DIR, exist_ok=True)
    # candidate logos keyed by folded api-football team name
    logos = {}
    for div, lid in API_LEAGUES.items():
        for season in SEASONS:
            try:
                data = _api_get(f"/teams?league={lid}&season={season}", api_key)
            except Exception as exc:
                progress(f"Crests: league {lid} season {season} failed ({exc}).")
                continue
            for entry in data.get("response") or []:
                t = entry.get("team") or {}
                if t.get("id") and t.get("name"):
                    logos.setdefault(dataio._fold(t["name"]), t["id"])
            if data.get("response"):
                break
            time.sleep(delay)
        progress(f"Crests: gathered logos for {LEAGUES.get(div, div)} "
                 f"({len(logos)} clubs known so far).")
        time.sleep(delay)

    all_known = [t for d in state.leagues() for t in state.teams(d)]
    got = already = 0
    missing = []
    seen = set()
    for div in state.leagues():
        for team in state.teams(div):
            if team in seen:
                continue
            seen.add(team)
            slug = dataio.crest_slug(team)
            dest = os.path.join(CRESTS_DIR, slug + ".png")
            if os.path.exists(dest):
                already += 1
                continue
            tid = logos.get(dataio._fold(team))
            if tid is None:
                # containment match ("Manchester United" contains our "Man United" -> try aliases)
                tid = _match_logo(team, logos)
            if tid is None:
                missing.append((div, team, slug + ".png"))
                continue
            try:
                _download(IMG.format(id=tid), dest)
                got += 1
                progress(f"Crests: {team} ok.")
            except Exception as exc:
                missing.append((div, team, slug + ".png"))
                progress(f"Crests: {team} download failed ({exc}).")
            time.sleep(delay)
    # coverage report next to the crests (gitignored, like the PNGs)
    try:
        with open(os.path.join(CRESTS_DIR, "coverage_report.txt"), "w",
                  encoding="utf-8") as f:
            f.write(f"# LiCeR-720+ crest coverage - {got + already} fetched/already, "
                    f"{len(missing)} missing\n")
            for div, team, fn in missing:
                f.write(f"{team}\t{LEAGUES.get(div, div)}\t{fn}\n")
    except OSError:
        pass
    progress(f"Crests done: {got} new, {already} already present, "
             f"{len(missing)} missing (see coverage_report.txt).")
    return got, already, missing


# football-data.co.uk short name -> official (folded) name, exact-ish
_ALIAS_EXACT = {
    "manchester utd": "manchester united", "man utd": "manchester united",
    "psg": "paris saint germain", "atl madrid": "atletico madrid",
    "atl. madrid": "atletico madrid", "sp braga": "sc braga",
    "sp lisbon": "sporting cp", "guimaraes": "vitoria guimaraes",
    "bodo/glimt": "fk bodo glimt", "bodoglimt": "fk bodo glimt",
    "slavia prague": "sk slavia praha", "slovan bratislava": "sk slovan bratislava",
    "aek athens": "aek athens fc", "hearts": "heart of midlothian",
    "ath bilbao": "athletic club", "ath madrid": "atletico madrid",
}

# football-data.co.uk short name -> fragment of the official name
_ALIAS_FRAG = {
    "man united": "manchester united", "man city": "manchester city",
    "nott'm forest": "nottingham forest", "wolves": "wolverhampton",
    "newcastle": "newcastle", "tottenham": "tottenham",
    "west ham": "west ham", "brighton": "brighton",
    "leeds": "leeds", "ath bilbao": "athletic club", "ath madrid": "atletico",
    "betis": "real betis", "sociedad": "real sociedad", "vallecano": "rayo",
    "milan": "ac milan", "inter": "inter", "verona": "hellas",
    "ein frankfurt": "eintracht frankfurt", "m'gladbach": "borussia m",
    "bayern munich": "bayern", "dortmund": "dortmund",
    "paris sg": "paris saint", "sp lisbon": "sporting cp",
    "buyuksehyr": "basaksehir", "st. gilloise": "union saint",
    "club brugge": "club brugge", "psg": "paris saint",
}


def _match_logo(team, logos):
    folded = dataio._fold(team)
    exact = _ALIAS_EXACT.get(team.lower()) or _ALIAS_EXACT.get(folded)
    if exact and exact in logos:
        return logos[exact]
    alias = _ALIAS_FRAG.get(team.lower())
    if alias:
        if alias in logos:
            return logos[alias]
        for name, tid in logos.items():
            if alias in name:
                return tid
    for name, tid in logos.items():
        if folded and (folded in name or name in folded):
            return tid
    return None
