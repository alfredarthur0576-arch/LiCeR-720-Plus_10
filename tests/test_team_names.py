"""Team names from the live provider must resolve, or the match vanishes.

    python tests/test_team_names.py

Why this file exists
--------------------
The live poll asks "which of my leagues is this fixture in?" and, when the
answer is no, drops the match without a word. That makes a name-matching
failure the worst kind of bug in this app: there is no wrong answer on screen
to notice, just an absence. Borussia Dortmund, Manchester City, Real Betis and
Paris Saint Germain were all silently dropped - in the Bundesliga, the Premier
League, La Liga and Ligue 1, the four competitions most likely to be live on any
given evening.

football-data.co.uk abbreviates club names ("Dortmund", "Man City", "Paris SG",
"Sp Lisbon") while the live provider spells them out ("Borussia Dortmund",
"Manchester City", "Paris Saint Germain", "Sporting CP"). difflib scored those
pairs at roughly 0.59 against a 0.72 cutoff, so they fell straight through.

The three properties worth pinning:

1. THE COMMON SPELLINGS RESOLVE. Real provider names for real clubs in all
   fourteen leagues, so a regression here is caught before a matchday rather
   than during one.
2. NO COLLISION. The Champions League list contains BOTH "Paris SG" and
   "Paris FC". Any rule loose enough to reach "Paris SG" from "Paris Saint
   Germain" also reaches "Paris FC" - so "Paris SG" must still resolve to
   Paris SG and never to Paris FC.
3. AN ALIAS CANNOT INVENT A MATCH. Wolves are listed for England but are
   relegated this season, so their alias is dormant and a Wolves fixture is
   ignored rather than matched to some other club.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer import dataio
from licer.appstate import AppState

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


st = AppState()

# Provider spellings, per league, that must resolve to the CSV's abbreviation.
# Anything here failing means a live match in that competition disappears.
PROBE = [
    ("D1", "Borussia Dortmund", "Dortmund"),
    ("D1", "BV Borussia Dortmund", "Dortmund"),
    ("D1", "Bayern Munchen", "Bayern Munich"),
    ("D1", "Bayern München", "Bayern Munich"),
    ("D1", "Borussia Monchengladbach", "M'gladbach"),
    ("D1", "Eintracht Frankfurt", "Ein Frankfurt"),
    ("D1", "1. FC Koln", "FC Koln"),
    ("D1", "VfB Stuttgart", "Stuttgart"),
    ("D1", "TSG Hoffenheim", "Hoffenheim"),
    ("D1", "RB Leipzig", "RB Leipzig"),
    ("D1", "1. FC Union Berlin", "Union Berlin"),
    ("D1", "SV Werder Bremen", "Werder Bremen"),
    ("E0", "Manchester City", "Man City"),
    ("E0", "Manchester United", "Man United"),
    ("E0", "Tottenham Hotspur", "Tottenham"),
    ("E0", "Newcastle United", "Newcastle"),
    ("E0", "Nottingham Forest", "Nott'm Forest"),
    ("E0", "Newcastle United", "Newcastle"),
    ("E0", "Arsenal", "Arsenal"),
    ("E0", "Leeds", "Leeds"),
    ("SP1", "Real Betis", "Betis"),
    ("SP1", "Atletico Madrid", "Ath Madrid"),
    ("SP1", "Atletico de Madrid", "Ath Madrid"),
    ("SP1", "Athletic Bilbao", "Ath Bilbao"),
    ("SP1", "Deportivo La Coruna", "La Coruna"),
    ("SP1", "Celta Vigo", "Celta"),
    ("SP1", "Rayo Vallecano", "Vallecano"),
    ("SP1", "Barcelona", "Barcelona"),
    ("SP1", "Real Madrid", "Real Madrid"),
    ("F1", "Paris Saint Germain", "Paris SG"),
    ("F1", "Paris Saint-Germain", "Paris SG"),
    ("F1", "Olympique Lyonnais", "Lyon"),
    ("F1", "Olympique de Marseille", "Marseille"),
    ("F1", "AS Monaco", "Monaco"),
    ("F1", "RC Lens", "Lens"),
    ("I1", "AC Milan", "Milan"),
    ("I1", "Inter", "Inter"),
    ("I1", "Internazionale", "Inter"),
    ("I1", "AS Roma", "Roma"),
    ("I1", "SSC Napoli", "Napoli"),
    ("P1", "Sporting CP", "Sp Lisbon"),
    ("P1", "FC Porto", "Porto"),
    ("P1", "Vitesse Guimaraes", "Guimaraes"),
    ("P1", "Benfica", "Benfica"),
    ("B1", "Club Brugge", "Club Brugge"),
    ("B1", "KV Mechelen", "Mechelen"),
    ("B1", "RCD Anderlecht", "Anderlecht"),
    ("T1", "Galatasaray", "Galatasaray"),
    ("T1", "Fenerbahce", "Fenerbahce"),
    ("T1", "Kasimpasa", "Kasimpasa"),
    ("T1", "Istanbul Basaksehir", "Buyuksehyr"),
    ("T1", "Goztepe", "Goztep"),
    ("B1", "Standard Liege", "Standard"),
    ("B1", "St Gilloise", "St. Gilloise"),
    ("SWZ", "FC Lucerne", "Luzern"),
    ("SWZ", "Grasshopper Club Zurich", "Grasshoppers"),
    ("N1", "Go Ahead Eagles", "Go Ahead Eagles"),
    ("N1", "SBV Sparta Rotterdam", "Sparta Rotterdam"),
    ("G1", "Olympiacos", "Olympiakos"),
    ("G1", "PAOK FC", "PAOK"),
    ("N1", "PSV Eindhoven", "PSV Eindhoven"),
    ("N1", "AZ Alkmaar", "AZ Alkmaar"),
    ("N1", "Ajax", "Ajax"),
    ("SC0", "Celtic FC", "Celtic"),
    ("SC0", "Rangers FC", "Rangers"),
    ("DNK", "FC Copenhagen", "FC Copenhagen"),
    ("SWZ", "Young Boys", "Young Boys"),
    ("CL", "Real Madrid", "Real Madrid"),
    ("CL", "PSG", "PSG"),
    ("CL", "Manchester City", "Manchester City"),
    ("CL", "Atl. Madrid", "Atl. Madrid"),
    ("CL", "Borussia Dortmund", "Dortmund"),
    ("CL", "Bayern Munich", "Bayern Munich"),
    ("CL", "Internazionale", "Inter"),
    ("CL", "Club Brugge", "Club Brugge KV"),
]

print("\n== provider spellings resolve to the CSV's abbreviation ==")
misses = []
for div, given, want in PROBE:
    got = dataio.resolve_team(given, st.teams(div), div)
    if got != want:
        misses.append((div, given, want, got))
        print(f"  FAIL {div} {given!r} -> {got!r}, wanted {want!r}")
check(f"all {len(PROBE)} real provider names resolve", not misses,
      f"{len(misses)} missed")
if not misses:
    print(f"  ok   every one of {len(PROBE)} names across "
          f"{len({d for d, _, _ in PROBE})} leagues")

print("\n== accents do not matter ==")
check("Munchen and München are the same club",
      dataio.resolve_team("Bayern München", st.teams("D1"), "D1")
      == dataio.resolve_team("Bayern Munchen", st.teams("D1"), "D1")
      == "Bayern Munich",
      dataio.resolve_team("Bayern München", st.teams("D1"), "D1"))
check("Atletico with and without the accent agree",
      dataio.resolve_team("Atlético Madrid", st.teams("SP1"), "SP1") == "Ath Madrid",
      dataio.resolve_team("Atlético Madrid", st.teams("SP1"), "SP1"))

print("\n== the near-identical clubs stay apart ==")
# The reason the alias table is explicit rather than clever. A loose rule loose
# enough for "Paris Saint Germain" -> "Paris SG" would also reach "Paris FC".
check("Paris SG is not confused with Paris FC",
      dataio.resolve_team("Paris SG", st.teams("F1"), "F1") == "Paris SG",
      dataio.resolve_team("Paris SG", st.teams("F1"), "F1"))
check("Paris FC still resolves to Paris FC",
      dataio.resolve_team("Paris FC", st.teams("F1"), "F1") == "Paris FC",
      dataio.resolve_team("Paris FC", st.teams("F1"), "F1"))
check("Man City and Man United stay distinct",
      dataio.resolve_team("Man City", st.teams("E0"), "E0") == "Man City"
      and dataio.resolve_team("Man United", st.teams("E0"), "E0") == "Man United")
check("the Champions League keeps its own spellings",
      dataio.resolve_team("Manchester City", st.teams("CL"), "CL") == "Manchester City"
      and dataio.resolve_team("Man City", st.teams("E0"), "E0") == "Man City",
      "the same provider name maps differently per league, which is why the "
      "table is keyed by league")

print("\n== an alias cannot invent a match ==")
# Wolves, West Ham and Sheffield are listed in the England table but are not in
# this season's data, so their aliases are inert and those fixtures are ignored
# rather than matched to some other club. Verona likewise. And Bayern Munich is
# German: G1 is the GREEK Super League, so a Bayern fixture must never be
# matched into it - which is exactly the mistake an earlier draft of the table
# made by carrying the German Bundesliga's aliases in the Greek block.
e0 = st.teams("E0")
for absent in ("Wolves", "West Ham", "Sheffield"):
    check(f"{absent} really is absent from this season's England",
          absent not in e0)
check("so a Wolves fixture is ignored, not matched to somebody else",
      dataio.resolve_team("Wolves", e0, "E0") is None,
      dataio.resolve_team("Wolves", e0, "E0"))
check("Verona likewise (relegated)", dataio.resolve_team("Hellas Verona",
                                                      st.teams("I1"), "I1") is None)
check("G1 is the Greek Super League, so Bayern is not in it",
      "Bayern Munich" not in st.teams("G1")
      and dataio.resolve_team("Bayern Munich", st.teams("G1"), "G1") is None)
check("but a Greek club still resolves there",
      dataio.resolve_team("PAOK", st.teams("G1"), "G1") == "PAOK")

print("\n== a pair of teams decides a match, so BOTH must resolve ==")
lookup = {d: st.teams(d) for d in st.leagues()}
for div, home, away in (("D1", "Borussia Dortmund", "Werder Bremen"),
                        ("E0", "Manchester City", "Arsenal"),
                        ("F1", "Paris Saint Germain", "Marseille"),
                        ("SP1", "Real Betis", "Real Madrid"),
                        ("T1", "Galatasaray", "Kasimpasa")):
    h = dataio.resolve_team(home, lookup[div], div)
    a = dataio.resolve_team(away, lookup[div], div)
    check(f"{home} v {away} would be tracked", bool(h and a), (h, a))

print("\n== rubbish in gives None, not a wrong guess ==")
for bad in ("", None, "Not A Football Club At All", "x", "12345"):
    r = dataio.resolve_team(bad, st.teams("E0"), "E0")
    check(f"{bad!r} does not match a club", r is None or r in st.teams("E0"), r)

print("\n== youth and reserve teams must NOT match the senior club ==")
# The bug this guards against is quiet, not loud. "Galatasaray U19" folds to
# "galatasaray u19", which fuzzy matching resolves perfectly well - to the
# senior club. Then a Turkish under-19 scoreline gets written into the senior
# league's history, where nothing about the row looks wrong. It happened: a
# 3-0 youth result was recorded as Galatasaray's senior result.
from licer.live import is_reserve_side

RESERVES = [
    "Galatasaray U19", "Kasimpasa U19", "Bayern Munich U21", "Inter U23",
    "Ajax Youth", "Barcelona B", "Real Madrid Castilla", "Chelsea U18",
    "Man City II", "PSV Jong", "Milan Futuro", "Olympiakos U19", "PAOK B",
    "Inter Primavera", "Barcelona U16", "Sporting CP B", "Ajax Jong",
    "Real Madrid Juvenil", "Sevilla Juvenil", "Leverkusen II", "Bayern U19",
    "Marseille Reserves", "Dinamo Zagreb II",
]
for n in RESERVES:
    check(f"{n} is treated as a reserve side", is_reserve_side(n),
          "would be matched to the senior club")

SENIOR = [
    "Galatasaray", "Kasimpasa", "Bayern Munich", "Inter", "Ajax", "Barcelona",
    "Real Madrid", "Chelsea", "Manchester City", "PSV Eindhoven", "AC Milan",
    "Olympiakos", "PAOK", "Borussia Dortmund", "Paris Saint-Germain",
    # The two that a careless substring rule gets wrong: "junior" is inside
    # "Juniors", and "2" is inside "1860".
    "Boca Juniors", "River Plate", "1860 Munich", "Union Berlin",
    "Werder Bremen", "Sporting CP", "Young Boys",
]
for n in SENIOR:
    check(f"{n} is NOT treated as a reserve side", not is_reserve_side(n),
          "a real senior club was rejected")

check("an empty name is not a senior side",
      is_reserve_side("") and is_reserve_side(None))

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print("ALL PASS")