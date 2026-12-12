"""
Download UPCOMING fixtures so the Daily Odds section has something to pick from.

    python tools/fetch_fixtures.py            refresh _upcoming_fixtures.csv
    python tools/fetch_fixtures.py --list     no internet: show what would be asked for
    python tools/fetch_fixtures.py --verify   what is on disk, and how fresh

Why this exists
---------------
Everything else in the app works from finished matches. A bet slip has to be
built from matches that have NOT happened yet, and there were none: the data
folder held no fixtures at all, so the Daily Odds section had nothing to choose
from.

Where the fixtures come from, and why not football-data.co.uk
-------------------------------------------------------------
The obvious source is football-data.co.uk's fixtures.csv, which is what the
README told you to download. At the moment that file is no use: it serves 12
rows, all English Conference - a division this app does not even load - and the
per-season paths under /mmz4281/<season>/ all return 404. SofaScore's public
API refuses programmatic access with a 403.

TheSportsDB is already in this app for the club crests, and its per-league
fixture endpoints do work on the free key:

    eventsnextleague.php?id=<league>                  the next one
    eventsround.php?id=<league>&r=<round>&s=<season>  a whole matchday

So that is what this uses. The league ids are in THESPORTSDB_LEAGUES in
licer/config.py, read off real team records rather than guessed.

The honest limitation: THE EVENT PAYLOAD HAS NO ODDS. Not one price field. So a
slip built from these shows the model's fair odds - 1 divided by its
probability - which is what a leg is worth if the model is right, and nothing
more. To turn that into real bookmaker odds and a real edge, paste your
SportyBet price next to a leg; the app already has that box on Predictions.

Team names
----------
TheSportsDB spells clubs as the club spells them, and the club CSVs use
football-data.co.uk's shorter names, so they do not always match: TheSportsDB
says "AGF Aarhus", "Sonderjyske" and "AC Horsens" where the CSV says "Aarhus",
"Sonderjyske" and "Horsens". The name written into the CSV is therefore looked
up against the clubs the app already knows (resolve_team in licer/dataio.py),
and a fixture whose teams cannot be resolved is left out rather than written as a
match that will never join up.
"""
import argparse
import csv
import datetime
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from licer.appstate import AppState                    # noqa: E402
from licer.config import (BASE_DIR, DATA_DIR,          # noqa: E402
                          FIXTURES_FILE, LEAGUES, THESPORTSDB_LEAGUES)
from licer.dataio import resolve_team                  # noqa: E402

API = "https://www.thesportsdb.com/api/v1/json/3"
UA = {"User-Agent": "LiCeR-720/2.0 (personal football analysis tool; local use)"}
OUT = os.path.join(DATA_DIR, FIXTURES_FILE)

# Same layout as a football-data.co.uk file: the score and odds columns are
# present but empty, which is what makes the loader treat these as fixtures
# rather than played results.
FIELDS = ["Div", "Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR",
          "B365H", "B365D", "B365A", "B365>2.5", "B365<2.5",
          "AvgH", "AvgD", "AvgA"]

# TheSportsDB uses a club's full registered name where the football-data.co.uk
# CSVs use the short one, and the two do not always match. "Leeds United" is
# "Leeds", "Borussia Dortmund" is "Dortmund" - those fall out of a
# word-boundary containment test below. Some cannot be derived at all, because
# the name is not a shortening but a different one, so they are named here.
# Add an entry when a new fixture fails to match; nothing else needs changing.
LONG_NAMES = {
    "heart of midlothian": "Hearts",
    "paris saint germain": "Paris SG",
    "union saint gilloise": "St. Gilloise",
    "ofi": "OFI Crete",
    "volos": "Volos NFC",
    # Our CSV spells these two in a form no rule can derive from: the Bundesliga
    # club carries a leading "FC" the API omits, and the Turkish one is a
    # mangled transliteration ("Buyuksehyr") of "Istanbul Basaksehir".
    "koln": "FC Koln",
    "istanbul basaksehir": "Buyuksehyr",
    "amed": "Amedspor",
    "sporting cp": "Sp Lisbon",
    "nottingham forest": "Nott'm Forest",
    "manchester united": "Man United",
    "manchester city": "Man City",
    "wolverhampton wanderers": "Wolves",
    "brighton and hove albion": "Brighton",
    "brighton hove albion": "Brighton",
    "sheffield united": "Sheffield United",
    "west ham united": "West Ham",
    "newcastle united": "Newcastle",
    "tottenham hotspur": "Tottenham",
    "leeds united": "Leeds",
    "borussia dortmund": "Dortmund",
    "borussia monchengladbach": "Mgladbach",
    "bayern munchen": "Bayern Munich",
    "eintracht frankfurt": "Ein Frankfurt",
    "vfb stuttgart": "Stuttgart",
    "olympique marseille": "Marseille",
    "olympique lyonnais": "Lyon",
    "afc ajax": "Ajax",
    "psv eindhoven": "PSV Eindhoven",
    "feyenoord rotterdam": "Feyenoord",
    "sp vgg greuther furth": "Greuther Furth",
    "1 fc union berlin": "Union Berlin",
    "vfl wolfsburg": "Wolfsburg",
    "tsg 1899 hoffenheim": "Hoffenheim",
    "fsv mainz 05": "Mainz",
    "1 fsv lokomotive leipzig": "Rbleipzig",
}

# Letters that carry an accent by shape rather than a combining mark, so NFKD
# leaves them alone. Turkish club names are full of them.
_FOLD_MAP = str.maketrans({
    "ı": "i", "İ": "i", "ø": "o", "Ø": "o", "đ": "d", "Đ": "d",
    "ð": "d", "Ð": "d", "ł": "l", "Ł": "l", "ß": "ss",
    "æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe",
})


def _fold(text):
    """Lower-case, accents folded, everything else collapsed to single spaces.

    TheSportsDB spells clubs the way the club does - "Deportivo Alaves" with an
    acute, "Koln" with an umlaut, "Istanbul Basaksehir" with Turkish dotless i
    and s-cedilla - while the football-data.co.uk CSVs are plain ASCII. Reducing
    to a-z0-9 would DELETE those letters rather than transliterate them, turning
    "Alaves" into "Alavs", so they are folded properly first and only then
    reduced to words.
    """
    folded = "".join(c for c in unicodedata.normalize("NFKD", text or "")
                     if not unicodedata.combining(c))
    folded = folded.translate(_FOLD_MAP).lower()
    return " ".join(re.findall(r"[a-z0-9]+", folded))


def match_team(name, known, all_known=()):
    """Map a TheSportsDB club name onto one of the app's own club names.

    Four tries, cheapest first: the normal resolver, then a whole-word
    containment test that catches a club's longer official name ("Leeds United"
    for "Leeds", "Deportivo Alaves" for "Alaves"), then LONG_NAMES for the ones
    no rule can derive, then the same tests against EVERY club in the app.

    That last one matters for the Champions League, whose round is full of
    clubs from divisions this app does not load (Lech Poznan, Dinamo Zagreb)
    and correctly leaves them out - there is no model for a club it has never
    seen. But it also contains sides that belong to a domestic league we DO
    load, such as AGF Aarhus and Thun, and those should be usable. `known` is
    the competition's own team list; `all_known` is every club on file.

    Returns None rather than guessing when nothing matches, so an unmatched
    fixture is left out instead of written as a match that will never join up.
    """
    if not name:
        return None
    for pool in ([known] if not all_known else [known, all_known]):
        hit = _match_in(name, pool)
        if hit:
            return hit
    return None


def _match_in(name, known):
    hit = resolve_team(name, known)
    if hit:
        return hit
    key = _fold(name)
    if key in LONG_NAMES and LONG_NAMES[key] in known:
        return LONG_NAMES[key]
    target = set(key.split())
    if not target:
        return None
    for cand in known:
        cw = set(_fold(cand).split())
        if not cw or cw == target:
            continue
        # our short name is made up of words from their longer one
        if cw <= target:
            return cand
    return None


def get_json(url, tries=3):
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < tries - 1:
                wait = int(exc.headers.get("Retry-After") or 0) or (8 * (attempt + 1))
                print(f"    rate limited, waiting {wait}s ...")
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == tries - 1:
                raise
            time.sleep(3 * (attempt + 1))


def events_of(payload):
    """The endpoint returns {"events": "..."} junk on the free key for some
    paths, so only real dicts are kept."""
    return [e for e in (payload.get("events") or []) if isinstance(e, dict)]


def is_upcoming(e):
    """Not played yet, and not postponed. strStatus 'NS' means not started."""
    if str(e.get("strPostponed") or "").lower() == "yes":
        return False
    return str(e.get("strStatus") or "NS").upper() in ("NS", "TBD", "")


def season_label(state, div):
    """TheSportsDB's season string: '2026/27' -> '2026-2027'.

    The app's own season is '2026/27', with a TWO-digit closing year, so the
    second half has to be widened to four digits. Passing '2026-27' through
    unchanged makes the round endpoint match nothing and quietly returns an
    empty list, which looks exactly like "there is only one fixture".
    """
    s = state.current_season(div)
    if not s or "/" not in s:
        return None
    a, b = s.split("/", 1)
    b = b.strip()
    if len(b) == 2:
        b = a[:2] + b          # '27' -> '2027'
    return f"{a}-{b}"


def fetch_for(div, league_id, season, state, delay):
    """Upcoming fixtures for one league, with team names resolved to ours."""
    found, seen_round = [], None
    try:
        data = get_json(f"{API}/eventsnextleague.php?id={league_id}")
        evs = events_of(data)
        for e in evs:
            if is_upcoming(e) and seen_round is None:
                seen_round = e.get("intRound")
        if not [e for e in evs if is_upcoming(e)]:
            return [], 0
    except Exception as exc:
        print(f"    {div}: next endpoint failed ({type(exc).__name__})")
        return [], 0

    # The round endpoint gives the whole matchday, which is what makes a slip of
    # more than a few legs possible.
    if seen_round and season:
        try:
            data = get_json(f"{API}/eventsround.php?id={league_id}"
                            f"&r={seen_round}&s={season}")
            more = [e for e in events_of(data) if is_upcoming(e)]
            if more:
                found = more
            time.sleep(delay)
        except Exception as exc:
            print(f"    {div}: round endpoint failed ({type(exc).__name__}), "
                  f"keeping the single next fixture")
    if not found:
        found = [e for e in evs if is_upcoming(e)]

    known = list(state.teams(div))
    all_known = [t for d in state.leagues() for t in state.teams(d)]
    rows, skipped = [], 0
    for e in found:
        home = match_team(e.get("strHomeTeam") or "", known, all_known)
        away = match_team(e.get("strAwayTeam") or "", known, all_known)
        if not home or not away or home == away:
            skipped += 1
            continue
        ts = e.get("strTimestamp") or ""
        try:
            when = datetime.datetime.fromisoformat(ts)
            date_s, time_s = when.strftime("%d/%m/%Y"), when.strftime("%H:%M")
        except ValueError:
            try:
                when = datetime.datetime.strptime(e.get("dateEvent") or "", "%Y-%m-%d")
                date_s, time_s = when.strftime("%d/%m/%Y"), "20:00"
            except ValueError:
                continue
        rows.append([div, date_s, time_s, home, away, "", "", ""] + [""] * 8)
    return rows, skipped


def main():
    ap = argparse.ArgumentParser(description="Download upcoming fixtures from TheSportsDB")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--delay", type=float, default=2.0)
    args = ap.parse_args()

    state = AppState()

    if args.list:
        print(f"{len(THESPORTSDB_LEAGUES)} leagues mapped to TheSportsDB ids.\n")
        for div, lid in THESPORTSDB_LEAGUES.items():
            s = season_label(state, div)
            print(f"  {div:4} id={lid:<5} {LEAGUES.get(div, div):24} season={s}")
        print("\n  No key needed, but note: these events carry no odds.")
        return 0

    if args.verify:
        if not os.path.exists(OUT):
            print("  no _upcoming_fixtures.csv - run  python tools/fetch_fixtures.py")
            return 1
        with open(OUT, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        dates = sorted({r["Date"] for r in rows if r.get("Date")})
        per = {}
        for r in rows:
            per[r["Div"]] = per.get(r["Div"], 0) + 1
        print(f"  {len(rows)} upcoming fixture(s) in {os.path.basename(OUT)}")
        print(f"  dates: {', '.join(dates) if dates else 'none'}")
        for d in sorted(per):
            print(f"    {d:4} {per[d]:3}   {LEAGUES.get(d, d)}")
        return 0

    rows, total_skipped = [], 0
    print(f"Fetching upcoming fixtures for {len(THESPORTSDB_LEAGUES)} leagues...\n")
    for div, lid in THESPORTSDB_LEAGUES.items():
        if div not in state.leagues():
            print(f"  {div:4} skipped - no CSV loaded for that league")
            continue
        season = season_label(state, div)
        got, skipped = fetch_for(div, lid, season, state, args.delay)
        total_skipped += skipped
        rows.extend(got)
        note = f"  ({skipped} team name(s) unresolved, left out)" if skipped else ""
        print(f"  {div:4} {len(got):3} fixture(s)  {LEAGUES.get(div, div)}{note}")
        time.sleep(args.delay)

    if not rows:
        print("\nNothing came back. Try again in a bit - the free key throttles.")
        return 1

    rows.sort(key=lambda r: (r[1], r[0], r[2]))
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        w.writerows(rows)

    print(f"\nWrote {len(rows)} upcoming fixture(s) to "
          f"{os.path.relpath(OUT, BASE_DIR)}")
    if total_skipped:
        print(f"  {total_skipped} were left out because TheSportsDB spells a club "
              f"differently and it could not be matched; add it to "
              f"tools/crest_aliases.json-style mapping in licer/dataio.py if that "
              f"keeps happening.")
    print("  No prices in this file - the Daily Odds section will show the model's "
          "fair odds until you add your own on the Predictions page.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
