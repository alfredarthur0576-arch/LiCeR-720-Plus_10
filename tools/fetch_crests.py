"""
Download club crests into the crests/ folder. Needs internet - run this on your
own PC, not in a sandbox.

    python tools/fetch_crests.py            fetch every crest that's missing
    python tools/fetch_crests.py --list      no internet needed: just print, for
                                              every team in your loaded data, the
                                              exact file name and the name that
                                              will be searched for - use this to
                                              sanity-check before downloading
    python tools/fetch_crests.py --retry     also retry teams marked MISSING
                                              last time (by default already-missing
                                              teams are skipped after the first try)

Crests come from TheSportsDB's free test key, matched by team name. It is
best-effort: obscure lower-league sides may not be in that database at all.
Whatever cannot be found is listed at the end AND written to
crests/coverage_report.txt, with the exact file name to save a picture as
yourself (right-click a badge on Wikipedia or the club's own site > Save Image
As...) if you want that team to stop showing the plain yellow badge. Club
crests belong to the clubs - keep them for personal / internal use.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer.appstate import AppState  # noqa: E402
from licer.config import CRESTS_DIR, LEAGUES  # noqa: E402

COUNTRY = {"E0": "England", "SP1": "Spain", "I1": "Italy", "D1": "Germany", "F1": "France",
           "SC0": "Scotland", "T1": "Turkey", "B1": "Belgium", "P1": "Portugal",
           "N1": "Netherlands"}

# football-data.co.uk short name -> full name TheSportsDB is more likely to know.
# Only needed where the short name is not already a name the site would recognise.
ALIAS = {
    # England
    "Man United": "Manchester United", "Man City": "Manchester City",
    "Nott'm Forest": "Nottingham Forest", "Wolves": "Wolverhampton Wanderers",
    "Newcastle": "Newcastle United", "Tottenham": "Tottenham Hotspur",
    "West Ham": "West Ham United", "Brighton": "Brighton and Hove Albion",
    "Leeds": "Leeds United", "Leicester": "Leicester City", "Ipswich": "Ipswich Town",
    "Hull": "Hull City", "Coventry": "Coventry City",

    # Spain
    "Alaves": "Deportivo Alaves", "Ath Bilbao": "Athletic Bilbao",
    "Ath Madrid": "Atletico Madrid", "Betis": "Real Betis", "Celta": "Celta Vigo",
    "Elche": "Elche CF", "Espanol": "Espanyol", "Getafe": "Getafe CF",
    "La Coruna": "Deportivo La Coruna", "Levante": "Levante UD", "Malaga": "Malaga CF",
    "Osasuna": "CA Osasuna", "Santander": "Racing Santander", "Sociedad": "Real Sociedad",
    "Vallecano": "Rayo Vallecano", "Villarreal": "Villarreal CF",

    # Italy
    "Milan": "AC Milan", "Inter": "Inter Milan", "Verona": "Hellas Verona",
    "Roma": "AS Roma", "Lazio": "SS Lazio", "Napoli": "SSC Napoli",
    "Fiorentina": "ACF Fiorentina", "Atalanta": "Atalanta BC",
    "Bologna": "Bologna FC 1909", "Cagliari": "Cagliari Calcio", "Como": "Como 1907",
    "Frosinone": "Frosinone Calcio", "Genoa": "Genoa CFC", "Juventus": "Juventus FC",
    "Lecce": "US Lecce", "Monza": "AC Monza", "Parma": "Parma Calcio 1913",
    "Sassuolo": "US Sassuolo", "Torino": "Torino FC", "Udinese": "Udinese Calcio",
    "Venezia": "Venezia FC",

    # Germany
    "Bayern Munich": "Bayern Munich", "Dortmund": "Borussia Dortmund",
    "Leverkusen": "Bayer Leverkusen", "M'gladbach": "Borussia Monchengladbach",
    "Ein Frankfurt": "Eintracht Frankfurt", "FC Koln": "FC Koln",
    "Hamburg": "Hamburger SV", "Stuttgart": "VfB Stuttgart", "Freiburg": "SC Freiburg",
    "Mainz": "Mainz 05", "Wolfsburg": "VfL Wolfsburg", "Augsburg": "FC Augsburg",
    "Werder Bremen": "Werder Bremen", "Union Berlin": "Union Berlin",
    "Heidenheim": "FC Heidenheim", "Hoffenheim": "TSG Hoffenheim", "Bochum": "VfL Bochum",
    "Schalke 04": "Schalke 04", "Elversberg": "SV Elversberg",
    "Paderborn": "SC Paderborn 07", "RB Leipzig": "RB Leipzig",

    # France
    "Paris SG": "Paris Saint-Germain", "Marseille": "Olympique de Marseille",
    "Lyon": "Olympique Lyonnais", "Monaco": "AS Monaco", "Lille": "LOSC Lille",
    "Nice": "OGC Nice", "Lens": "RC Lens", "Rennes": "Stade Rennais",
    "St Etienne": "AS Saint-Etienne", "Reims": "Stade de Reims", "Angers": "Angers SCO",
    "Auxerre": "AJ Auxerre", "Brest": "Stade Brestois 29", "Le Havre": "Le Havre AC",
    "Le Mans": "Le Mans FC", "Lorient": "FC Lorient", "Paris FC": "Paris FC",
    "Strasbourg": "RC Strasbourg Alsace", "Toulouse": "Toulouse FC",
    "Troyes": "ES Troyes AC",

    # Scotland
    "Hearts": "Heart of Midlothian", "Falkirk": "Falkirk FC",

    # Turkey
    "Buyuksehyr": "Istanbul Basaksehir", "Corum": "Corum FK",
    "Erzurumspor": "BB Erzurumspor", "Gaziantep": "Gaziantep FK",
    "Genclerbirligi": "Genclerbirligi SK", "Goztep": "Goztepe",
    "Rizespor": "Caykur Rizespor",

    # Belgium
    "Anderlecht": "RSC Anderlecht", "St. Gilloise": "Union Saint-Gilloise",
    "St Truiden": "Sint-Truidense", "Standard": "Standard Liege",
    "Antwerp": "Royal Antwerp", "Oud-Heverlee Leuven": "OH Leuven",
    "Beveren": "SK Beveren", "Charleroi": "R Charleroi SC",
    "Club Brugge": "Club Brugge KV", "Genk": "KRC Genk", "Gent": "KAA Gent",
    "Kortrijk": "KV Kortrijk", "Mechelen": "KV Mechelen", "Waregem": "Zulte Waregem",
    "Westerlo": "KVC Westerlo",

    # Portugal
    "Sp Lisbon": "Sporting CP", "Sp Braga": "SC Braga",
    "Academico Viseu": "Academico de Viseu", "Alverca": "FC Alverca",
    "Arouca": "FC Arouca", "Casa Pia": "Casa Pia AC", "Estoril": "Estoril Praia",
    "Estrela": "Estrela da Amadora", "Famalicao": "FC Famalicao",
    "Gil Vicente": "Gil Vicente FC", "Guimaraes": "Vitoria Guimaraes",
    "Maritimo": "CS Maritimo", "Moreirense": "Moreirense FC", "Nacional": "CD Nacional",
    "Rio Ave": "Rio Ave FC", "Santa Clara": "CD Santa Clara",

    # Netherlands
    "Cambuur": "SC Cambuur", "Den Haag": "ADO Den Haag",
    "Excelsior": "Excelsior Rotterdam", "For Sittard": "Fortuna Sittard",
    "Groningen": "FC Groningen", "Heerenveen": "SC Heerenveen",
    "Nijmegen": "NEC Nijmegen", "Telstar": "SC Telstar", "Twente": "FC Twente",
    "Utrecht": "FC Utrecht", "Zwolle": "PEC Zwolle",
    "Fenerbahce": "Fenerbahce", "Galatasaray": "Galatasaray", "Besiktas": "Besiktas",

    # UEFA Champions League data sometimes spells the same clubs differently
    # from their domestic-league file (e.g. "PSG" here vs "Paris SG" in F1).
    "Atl. Madrid": "Atletico Madrid", "Manchester Utd": "Manchester United",
    "PSG": "Paris Saint-Germain", "PSV": "PSV Eindhoven",
    "Bodo/Glimt": "FK Bodo/Glimt", "LASK": "LASK Linz",
    "Sabah Baku": "FK Sabah", "Slavia Prague": "SK Slavia Praha",
    "Slovan Bratislava": "Slovan Bratislava", "Viking": "Viking FK",
}

# Clubs football-data.co.uk covers that are small enough TheSportsDB's free tier
# often has no page for at all. Still attempted, just flagged here so a MISSING
# result for these is expected rather than a sign something is broken.
LONGSHOT = {"Amedspor", "RAAL La Louviere", "Lommel SK", "Corum", "Le Mans",
           "Academico Viseu", "Alverca", "Casa Pia", "Estrela"}


def slug(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def fetch_json(url, tries=3):
    req = urllib.request.Request(url, headers={"User-Agent": "LiCeR-720/1.0"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError):
            if attempt == tries - 1:
                raise
            time.sleep(2)


def _search(query):
    data = fetch_json("https://www.thesportsdb.com/api/v1/json/3/searchteams.php?t="
                      + urllib.parse.quote(query))
    return [t for t in (data.get("teams") or []) if t.get("strSport") == "Soccer"]


def query_name(team):
    return ALIAS.get(team, team)


def find_badge(team, country):
    """Try the alias, then the raw CSV name, then a couple of common variants."""
    tried, candidates = set(), []
    q = query_name(team)
    candidates.append(q)
    if q != team:
        candidates.append(team)
    if not q.upper().startswith("FC ") and " FC" not in q:
        candidates.append(q + " FC")
    if q.startswith("FC "):
        candidates.append(q[3:])
    for query in candidates:
        if query in tried:
            continue
        tried.add(query)
        try:
            teams = _search(query)
        except Exception:
            teams = []
        if not teams:
            continue
        pick = next((t for t in teams if t.get("strCountry") == country), teams[0])
        badge = pick.get("strBadge") or pick.get("strTeamBadge")
        if badge:
            return badge, query
    return None, None


def all_teams(state):
    """div -> sorted team list, for every league currently in the data folder."""
    return {div: state.teams(div) for div in state.leagues()}


def main():
    args = sys.argv[1:]
    list_only = "--list" in args
    retry_missing = "--retry" in args

    state = AppState()
    by_div = all_teams(state)
    total = sum(len(v) for v in by_div.values())
    if not total:
        print("No teams found. Make sure your league CSVs are in the data folder first.")
        return

    if list_only:
        print(f"{total} team(s) across {len(by_div)} league(s). No internet used - this is "
             "just what fetch_crests.py will do when you run it for real.\n")
        for div, teams in by_div.items():
            print(f"== {LEAGUES.get(div, div)} ({len(teams)}) ==")
            for t in teams:
                dest = slug(t) + ".png"
                have = os.path.exists(os.path.join(CRESTS_DIR, dest))
                note = "  [already have a crest]" if have else ""
                flag = "  (long shot)" if t in LONGSHOT else ""
                print(f"  {t:26} -> search '{query_name(t)}'  file: {dest}{note}{flag}")
        return

    os.makedirs(CRESTS_DIR, exist_ok=True)
    report_path = os.path.join(CRESTS_DIR, "coverage_report.txt")
    prev_missing = set()
    if not retry_missing and os.path.exists(report_path):
        with open(report_path, encoding="utf-8") as f:
            prev_missing = {ln.split("\t")[0] for ln in f if ln.strip() and not ln.startswith("#")}

    got, skipped, missing = 0, 0, []
    for div, teams in by_div.items():
        country = COUNTRY.get(div, "")
        print(f"\n== {LEAGUES.get(div, div)} ==")
        for team in teams:
            dest = os.path.join(CRESTS_DIR, slug(team) + ".png")
            if os.path.exists(dest):
                skipped += 1
                continue
            if team in prev_missing and not retry_missing:
                print(f"skip    {team}  (missing last run - use --retry to try again)")
                missing.append((div, team))
                continue
            try:
                url, used_query = find_badge(team, country)
                if not url:
                    raise ValueError("no match on TheSportsDB")
                req = urllib.request.Request(url, headers={"User-Agent": "LiCeR-720/1.0"})
                with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
                    f.write(r.read())
                got += 1
                print(f"ok      {team}  (matched '{used_query}')")
            except Exception as exc:
                missing.append((div, team))
                print(f"MISSING {team}  ({exc})")
            time.sleep(2.2)   # be polite to the free service

    have_now = sum(1 for teams in by_div.values() for t in teams
                   if os.path.exists(os.path.join(CRESTS_DIR, slug(t) + ".png")))
    print(f"\nDownloaded {got} new crest(s) this run. {skipped} already had one. "
         f"{have_now}/{total} teams now have a real crest on disk.")

    with open(report_path, "w", encoding="utf-8") as f:
        f.write(f"# LiCeR-720+ crest coverage - {have_now}/{total} teams have a crest file\n")
        if missing:
            f.write("# Team\tLeague\tSave a picture as this exact file name in the crests folder\n")
            for div, team in missing:
                f.write(f"{team}\t{LEAGUES.get(div, div)}\t{slug(team)}.png\n")
    if missing:
        print(f"\n{len(missing)} team(s) could not be matched automatically. Written to "
             f"{report_path}. To fix one by hand: find the club's badge (Wikipedia, the "
             "club site), save it as a PNG using the exact file name shown, into the crests "
             "folder. Then restart the app or use Settings > Reload data.")
        for div, team in missing:
            print(f"   {slug(team) + '.png':28} <- {team}  ({LEAGUES.get(div, div)})")
    else:
        print("Every team now has a crest.")


if __name__ == "__main__":
    main()
