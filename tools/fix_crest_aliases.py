"""Fill crest gaps the API-Football pass couldn't match (v1.1.06).

Two passes, no API-Football quota spent:
1. ALIAS COPY - many "missing" clubs are the same club under another
   competition's spelling (ESPN "Wolverhampton Wanderers" vs football-data
   "Wolves"). If an existing badge's team name token-matches the missing
   team, copy the file (same club, same crest).
2. WIKIPEDIA - REST summary thumbnails for whatever is left, trying the
   plain name and a couple of variants ("FC X", "X FC").

Usage: python tools/fix_crest_aliases.py
"""
import json
import os
import shutil
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from licer.appstate import AppState          # noqa: E402
from licer.config import CRESTS_DIR          # noqa: E402
from licer.dataio import _fold, crest_slug   # noqa: E402

UA = {"User-Agent": "LiCeR-720+ crest fetch"}


def _wiki_thumb(title):
    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title)
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            d = json.loads(r.read())
    except Exception:
        return None
    return ((d.get("thumbnail") or {}).get("source") or "").split("?")[0] or None


def main():
    state = AppState()
    teams = []
    seen = set()
    for d in state.leagues():
        for t in state.teams(d):
            if t not in seen:
                seen.add(t)
                teams.append(t)
    have = {t: os.path.join(CRESTS_DIR, crest_slug(t) + ".png")
            for t in teams
            if os.path.exists(os.path.join(CRESTS_DIR, crest_slug(t) + ".png"))}
    missing = [t for t in teams if t not in have]
    print(f"{len(teams)} teams, {len(have)} badged, {len(missing)} missing")

    # ---- pass 1: alias copy (token containment between team names)
    copied = 0
    still = []
    have_words = {t: set(_fold(t).split()) for t in have}
    for team in missing:
        words = set(_fold(team).split())
        src = None
        for other, owords in have_words.items():
            if words and (words <= owords or owords <= words):
                src = have[other]
                break
        if src:
            shutil.copy2(src, os.path.join(CRESTS_DIR, crest_slug(team) + ".png"))
            have[team] = os.path.join(CRESTS_DIR, crest_slug(team) + ".png")
            have_words[team] = words
            copied += 1
            print(f"alias  {team} <- {os.path.basename(src)}")
        else:
            still.append(team)
    print(f"alias pass: {copied} copied, {len(still)} left")

    # ---- pass 2: Wikipedia thumbnails
    got = 0
    left = []
    for team in still:
        thumb = None
        for title in (team, team + " FC", "FC " + team):
            thumb = _wiki_thumb(title)
            if thumb:
                break
            time.sleep(0.4)
        if not thumb:
            left.append(team)
            continue
        try:
            req = urllib.request.Request(thumb, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                blob = r.read()
            if not blob.startswith(b"\x89PNG"):
                left.append(team)
                continue
            with open(os.path.join(CRESTS_DIR, crest_slug(team) + ".png"), "wb") as f:
                f.write(blob)
            got += 1
            print(f"wiki   {team} ok ({len(blob)} bytes)")
        except Exception as exc:
            print(f"wiki   {team} failed ({exc})")
            left.append(team)
        time.sleep(0.4)
    print(f"\nwikipedia pass: {got} fetched, {len(left)} still missing:")
    for t in left:
        print(f"  {t} -> {crest_slug(t)}.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
