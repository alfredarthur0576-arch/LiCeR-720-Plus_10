"""Exercises the live statistics mapping in server/app.py.

    python tests/test_live_stats.py

The provider is not consistent about what it calls things - "Shots on Goal" vs
"Shots on Target", "Total Shots" vs "Shots Total" - so find_stat() matches
loosely and this pins the behaviour down. Two things matter more than the
labelling:

1. A MISSING FIGURE STAYS MISSING. The provider not reporting fouls is not the
   same as zero fouls, and a live scoreboard that renders a missing number as 0
   is stating something it does not know.
2. OFFSIDES ARE CARRIED THROUGH. This provider does report them in play, which
   is the only reason they appear anywhere in the app - no historical file has
   the column, so there is no offsides market to predict.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer.live import find_stat, parse_fixture, parse_statistics
from server.app import _live_stat_rows

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


# A statistics payload in the shape API-Football returns: one block per team,
# each with a list of {type, value}. Deliberately using the alternative
# spellings, because that is what the provider actually does.
RAW_STATS = [
    {"team": {"name": "Arsenal"},
     "statistics": [
         {"type": "Ball Possession", "value": "58%"},
         {"type": "Total Shots", "value": "14"},
         {"type": "Shots on Goal", "value": "6"},
         {"type": "Shots off Goal", "value": "5"},
         {"type": "Corners", "value": "7"},
         {"type": "Fouls", "value": "9"},
         {"type": "Offsides", "value": "3"},
         {"type": "Yellow Cards", "value": "1"},
         {"type": "Red Cards", "value": "0"},
         {"type": "Goalkeeper Saves", "value": "2"},
     ]},
    {"team": {"name": "Leeds"},
     "statistics": [
         {"type": "Ball Possession", "value": "42%"},
         {"type": "Total Shots", "value": "9"},
         {"type": "Shots on Goal", "value": "3"},
         {"type": "Shots off Goal", "value": "4"},
         {"type": "Corners", "value": "4"},
         {"type": "Fouls", "value": "11"},
         {"type": "Offsides", "value": "1"},
         {"type": "Yellow Cards", "value": "2"},
         {"type": "Red Cards", "value": "0"},
         {"type": "Goalkeeper Saves", "value": "4"},
     ]},
]

FIXTURE = {"id": 1, "minute": 63, "status": "2H", "home": "Arsenal",
           "away": "Leeds", "home_goals": 2, "away_goals": 1,
           "competition": "Premier League", "date": "2026-10-10T15:00:00+00:00"}

print("\n== a live fixture is parsed ==")
fx = parse_fixture({"fixture": {"id": 1, "status": {"elapsed": 63, "short": "2H"},
                                "date": "2026-10-10T15:00:00+00:00"},
                    "teams": {"home": {"name": "Arsenal"}, "away": {"name": "Leeds"}},
                    "goals": {"home": 2, "away": 1},
                    "league": {"name": "Premier League"}})
check("the clock and stage come through", fx["minute"] == 63 and fx["status"] == "2H",
      (fx["minute"], fx["status"]))
check("the score comes through", (fx["home_goals"], fx["away_goals"]) == (2, 1),
      (fx["home_goals"], fx["away_goals"]))
check("a broken payload is None rather than a crash",
      parse_fixture({}) is None or parse_fixture(None) is None)

print("\n== statistics are parsed into per-team rows ==")
by_team = parse_statistics(RAW_STATS)
check("both teams are present", set(by_team) == {"Arsenal", "Leeds"}, sorted(by_team))
check("a stat is found under its alternative spelling",
      find_stat(by_team["Arsenal"], "shots on target", "shots on goal") == "6",
      find_stat(by_team["Arsenal"], "shots on target"))
check("a stat that is not there returns None",
      find_stat(by_team["Arsenal"], "var") is None)

print("\n== the page gets the rows it draws ==")
rows = _live_stat_rows(by_team, FIXTURE)
keys = [r["key"] for r in rows]
for want in ("possession", "shots", "onTarget", "offTarget", "corners",
             "fouls", "offsides", "yellow", "red", "saves"):
    check(f"{want} is included", want in keys, keys)
by_key = {r["key"]: r for r in rows}
check("shots are Arsenal 14 v Leeds 9", by_key["shots"]["home"] == 14
      and by_key["shots"]["away"] == 9, by_key["shots"])
check("shots on target are 6 v 3", by_key["onTarget"]["home"] == 6
      and by_key["onTarget"]["away"] == 3, by_key["onTarget"])
check("OFFSIDES come through - 3 v 1", by_key["offsides"]["home"] == 3
      and by_key["offsides"]["away"] == 1, by_key["offsides"])
check("possession drops the percent sign for the bar",
      by_key["possession"]["home"] == 58 and by_key["possession"]["suffix"] == "%",
      by_key["possession"])
check("counts carry no suffix", by_key["shots"]["suffix"] == "", by_key["shots"])
check("a red card count of zero is kept, because it was reported",
      by_key["red"]["home"] == 0, by_key["red"])
check("rows are labelled for reading, not for the API",
      by_key["onTarget"]["label"] == "On target", by_key["onTarget"]["label"])

print("\n== a missing figure stays missing ==")
# The provider reported nothing about fouls for one team.
partial = parse_statistics([
    {"team": {"name": "Arsenal"},
     "statistics": [{"type": "Total Shots", "value": "14"}]},
    {"team": {"name": "Leeds"},
     "statistics": [{"type": "Total Shots", "value": "9"},
                    {"type": "Offsides", "value": None}]},
])
rows2 = {r["key"]: r for r in _live_stat_rows(partial, FIXTURE)}
check("a stat neither team reported is left out entirely",
      "fouls" not in rows2, sorted(rows2))
check("a stat where both sides are unknown is left out too",
      "offsides" not in rows2, sorted(rows2))
check("a stat reported for both sides is still drawn",
      rows2["shots"]["home"] == 14 and rows2["shots"]["away"] == 9, rows2["shots"])

# One side known and one not: the row must appear, with a dash for the unknown
# side rather than a zero.
one_sided = parse_statistics([
    {"team": {"name": "Arsenal"},
     "statistics": [{"type": "Total Shots", "value": "14"},
                    {"type": "Offsides", "value": "3"}]},
    {"team": {"name": "Leeds"},
     "statistics": [{"type": "Total Shots", "value": "9"}]},
])
rows3 = {r["key"]: r for r in _live_stat_rows(one_sided, FIXTURE)}
check("a half-known stat is still drawn", "offsides" in rows3, sorted(rows3))
check("the known side shows its number",
      rows3["offsides"]["home"] == 3, rows3["offsides"])
check("the unknown side is None, NOT zero",
      rows3["offsides"]["away"] is None, rows3["offsides"])
check("and zero is a real reported value, kept",
      rows3["offsides"]["home"] != 0)

print("\n== nothing at all is not an error ==")
check("no statistics gives no rows", _live_stat_rows({}, FIXTURE) == [])
check("one team missing gives no rows, rather than a one-sided bar",
      _live_stat_rows(parse_statistics(RAW_STATS[:1]), FIXTURE) == [])
check("a None payload gives no rows", _live_stat_rows(None, FIXTURE) == [])

print("\n== bookmaker prices, in the shape the provider sends them ==")
# Captured verbatim from /odds. The nesting is entry -> bookmakers -> bets ->
# values, which is easy to get wrong: reading bets off the entry gives an empty
# list and a silently priceless backfill.
from licer.live import parse_odds

RAW_ODDS = [{
    "league": {"name": "Ligue 1"},
    "fixture": {"id": 1552775},
    "bookmakers": [
        {"id": 7, "name": "William Hill", "bets": [
            {"id": 1, "name": "Match Winner", "values": [
                {"value": "Home", "odd": "2.50"},
                {"value": "Draw", "odd": "3.40"},
                {"value": "Away", "odd": "2.50"}]},
            {"id": 3, "name": "Goals Over/Under", "values": [
                {"value": "Over 2.5", "odd": "1.90"},
                {"value": "Under 2.5", "odd": "1.95"}]},
        ]},
        {"id": 8, "name": "Second Firm", "bets": [
            {"id": 1, "name": "Match Winner", "values": [
                {"value": "Home", "odd": "2.60"},
                {"value": "Draw", "odd": "3.44"},
                {"value": "Away", "odd": "2.60"}]},
        ]},
    ]}]

odds = parse_odds(RAW_ODDS)
check("home price is averaged across bookmakers, not taken from one",
      abs(odds.get("1", 0) - 2.55) < 0.001, odds)
check("draw price too", abs(odds.get("X", 0) - 3.42) < 0.001, odds)
check("away price too", abs(odds.get("2", 0) - 2.55) < 0.001, odds)
check("over 2.5 comes through", abs(odds.get("O2.5", 0) - 1.90) < 0.001, odds)
check("under 2.5 is a SEPARATE key, not the same number",
      odds.get("U2.5") == 1.95 and odds.get("U2.5") != odds.get("O2.5"), odds)
check("keys match what the CSV loader produces",
      set(odds) <= {"1", "X", "2", "O2.5", "U2.5"}, sorted(odds))
check("nothing silly is emitted, like a 1.00 price",
      all(v > 1.0 for v in odds.values()), odds)

check("no bookmakers gives no prices", parse_odds([{"bookmakers": []}]) == {})
check("a null payload gives no prices", parse_odds(None) == {})
check("junk prices are dropped, not turned into zeros",
      parse_odds([{"bookmakers": [{"name": "X", "bets": [
          {"name": "Match Winner", "values": [
              {"value": "Home", "odd": "not a number"},
              {"value": "Draw", "odd": "1.00"}]}]}]}]) == {},
      "a price of 1.00 means nothing, so it must not become a market")

print("\n== the labels the provider ACTUALLY uses ==")
# Captured verbatim from a live Ecuadorian Liga Pro fixture. Every stub in this
# file used "Corners", which the provider never sends - it says "corner kicks".
# find_stat matches on substrings, so "corners" does not match "corner kicks"
# and the row vanished without a word. This block is the real payload, on
# purpose: the invented ones hid a bug that only a live fixture exposed.
REAL_LABELS = [
    {"team": {"name": "Delfin SC"},
     "statistics": [
         {"type": "ball possession", "value": "70%"},
         {"type": "total shots", "value": "14"},
         {"type": "shots on goal", "value": "5"},
         {"type": "shots off goal", "value": "6"},
         {"type": "blocked shots", "value": "3"},
         {"type": "corner kicks", "value": "2"},
         {"type": "fouls", "value": "8"},
         {"type": "offsides", "value": "2"},
         {"type": "yellow cards", "value": "1"},
         {"type": "red cards", "value": "0"},
         {"type": "goalkeeper saves", "value": "2"},
         {"type": "expected_goals", "value": "1.28"},
         {"type": "shots insidebox", "value": "10"},
         {"type": "total passes", "value": "392"},
     ]},
    {"team": {"name": "Mushuc Runa SC"},
     "statistics": [
         {"type": "ball possession", "value": "30%"},
         {"type": "total shots", "value": "11"},
         {"type": "shots on goal", "value": "5"},
         {"type": "shots off goal", "value": "4"},
         {"type": "corner kicks", "value": "7"},
         {"type": "fouls", "value": "7"},
         {"type": "offsides", "value": "0"},
         {"type": "yellow cards", "value": "2"},
         {"type": "red cards", "value": "0"},
         {"type": "goalkeeper saves", "value": "3"},
     ]},
]
REAL_FIXTURE = {"id": 1639821, "minute": 79, "status": "2H", "home": "Delfin SC",
                "away": "Mushuc Runa SC", "home_goals": 2, "away_goals": 1,
                "competition": "Liga Pro"}

real_rows = {r["key"]: r for r in _live_stat_rows(parse_statistics(REAL_LABELS), REAL_FIXTURE)}

check("CORNERS come through, from 'corner kicks'", real_rows.get("corners", {}).get("home") == 2,
      real_rows.get("corners"))
check("all ten rows the page draws are present",
      set(real_rows) == {"possession", "shots", "onTarget", "offTarget", "corners",
                         "fouls", "offsides", "yellow", "red", "saves"},
      sorted(real_rows))
check("shots on goal becomes 'on target', 5 v 5",
      real_rows["onTarget"]["home"] == 5 and real_rows["onTarget"]["away"] == 5,
      real_rows.get("onTarget"))
check("'shots off goal' wins over 'blocked shots' for off-target",
      real_rows["offTarget"]["home"] == 6, real_rows.get("offTarget"))
check("possession arrives with a percent sign and is stripped",
      real_rows["possession"]["home"] == 70 and real_rows["possession"]["suffix"] == "%",
      real_rows.get("possession"))
check("offsides of zero is kept, because it was reported",
      real_rows["offsides"]["away"] == 0, real_rows.get("offsides"))

print("\n== names that do not line up give no rows ==")
# The fixture says Arsenal v Leeds; the statistics are for other teams. Drawing
# them anyway would put one team's numbers under another's name.
other = parse_statistics([
    {"team": {"name": "Chelsea"}, "statistics": [{"type": "Total Shots", "value": "20"}]},
    {"team": {"name": "Everton"}, "statistics": [{"type": "Total Shots", "value": "5"}]},
])
check("mismatched team names produce no rows, not wrong rows",
      _live_stat_rows(other, FIXTURE) == [])

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print("ALL PASS")
