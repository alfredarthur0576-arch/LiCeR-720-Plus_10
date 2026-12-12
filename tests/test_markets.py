"""Exercises the new markets: shots, shots on target, bookings, GG & Over 2.5.

    python tests/test_markets.py

Three things are checked here, and the third is the important one.

1. SETTLEMENT. A prediction has to be scored against the real result correctly,
   or the tick and the cross are decoration.
2. NO DATA, NO NUMBER. Denmark, Switzerland and the Champions League have no
   corner, card or shot columns. A market on those matches has to return None -
   "cannot tell" - rather than a guess. An earlier version of this app reported
   a made-up 2.64 corners for exactly those leagues and offered to lay bets on
   it, and that is the failure this test exists to prevent.
3. THE HIT RATE IS NOT COUNTING BOTH SIDES. Over and Under, Yes and No, 1 / X / 2
   are mutually exclusive: exactly one wins, so counting all of them returns 50%
   and measures nothing. The first run of the scorecard reported exactly 50.0%
   for six different markets for precisely that reason.

Everything is synthetic and uses a throwaway database.
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer import markets as MK
from licer import scorecard as SC
from licer.dataio import Match
from licer.model import LeagueModel

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


D = datetime.date(2026, 10, 10)


def played(hg, ag, **stats):
    """A finished match with the given score and stat columns."""
    return Match(div="E0", date=D, time="15:00", home="Alpha", away="Beta",
                 fthg=hg, ftag=ag, **stats)


print("\n== shots on target settle on the actual count ==")
# 24 shots in total and 7 on target.
m = played(2, 1, hs=14, as_=10, hst=5, ast=2, hc=6, ac=5, hy=2, ay=3)
check("total shots is home plus away", m.hs + m.as_ == 24)
# 24 is BELOW a 24.5 line, so Under is the winner - and the line is half a
# point above the count precisely so a whole number can never straddle it.
check("over a line the count falls short of loses",
      MK.evaluate("SHT24.5", "Over", m) == "Lost")
check("under a line the count falls short of wins",
      MK.evaluate("SHT24.5", "Under", m) == "Won")
check("over a line the count clears wins",
      MK.evaluate("SHT21.5", "Over", m) == "Won")
check("on-target over the line wins",
      MK.evaluate("SOT4.5", "Over", m) == "Won")
check("on-target under the line loses",
      MK.evaluate("SOT4.5", "Under", m) == "Lost")
check("a count exactly on the line is Under, not Over",
      MK.evaluate("SOT7.5", "Over", m) == "Lost", MK.evaluate("SOT7.5", "Over", m))
check("bookings settle as one total",
      MK.evaluate("CRD4.5", "Over", m) == "Won", MK.evaluate("CRD4.5", "Over", m))

print("\n== GG and Over 2.5 needs BOTH conditions ==")
# The two conditions are separately checkable, and the combined market has to
# refuse to pay when only one of them is true.
cases = [
    (2, 2, True, "2-2: both scored and 4 goals, over 2.5"),
    (3, 1, True, "3-1: both scored and 4 goals, over 2.5"),
    (1, 1, False, "1-1: both scored but only 2 goals, under 2.5"),
    (2, 0, False, "2-0: over 2.5 but Leeds did not score"),
    (0, 0, False, "0-0: neither condition met"),
    (1, 0, False, "1-0: over 2.5 is false at 1 goal, and no clean sheet bonus"),
]
for hg, ag, expect, why in cases:
    mm = played(hg, ag)
    got_yes = MK.evaluate("GG25", "Yes", mm) == "Won"
    got_no = MK.evaluate("GG25", "No", mm) == "Won"
    check(f"GG25 on {why}", got_yes == expect and got_no == (not expect),
          f"Yes={'Won' if got_yes else 'Lost'} No={'Won' if got_no else 'Lost'}")
check("GG25 is never both sides",
      all(MK.evaluate("GG25", "Yes", played(a, b)) != MK.evaluate("GG25", "No", played(a, b))
          for a in range(5) for b in range(5)))

print("\n== no stat columns means no answer, not a guess ==")
# Exactly the Denmark / Switzerland / Champions League situation.
bare = played(2, 1)
check("a match with no shot columns says nothing about shots",
      MK.evaluate("SHT20.5", "Over", bare) is None)
check("a match with no shot columns says nothing about on target",
      MK.evaluate("SOT4.5", "Over", bare) is None)
check("a match with no card columns says nothing about bookings",
      MK.evaluate("CRD4.5", "Over", bare) is None)
check("a match with no corner columns says nothing about corners",
      MK.evaluate("COR9.5", "Over", bare) is None)
check("goals-based markets still work without stat columns",
      MK.evaluate("GG25", "Yes", bare) == "Won", MK.evaluate("GG25", "Yes", bare))
check("half-time markets still need half-time",
      MK.evaluate("H1X2", "1", bare) is None)
half = played(2, 1, hthg=1, htag=0)
check("half-time markets work when half-time is known",
      MK.evaluate("H1X2", "1", half) == "Won")
check("an unplayed match settles nothing",
      all(MK.evaluate(c, s, Match(div="E0", date=D, time="15:00", home="A", away="B")) is None
          for c, s in (("1X2", "1"), ("GG25", "Yes"), ("SOT4.5", "Over"))))

print("\n== the model offers the new markets, and only where it can ==")
# A synthetic season: the same shape as a real football-data.co.uk file, where
# the shot columns travel with the corner columns.
def season(with_stats: bool):
    out = []
    teams = [f"T{i}" for i in range(8)]
    day = datetime.date(2025, 8, 1)
    for n in range(80):
        h, a = teams[n % 8], teams[(n * 3 + 1) % 8]
        hg, ag = (n * 7 + 1) % 4, (n * 5 + 2) % 3
        stats = {}
        if with_stats:
            stats = dict(hs=10 + (n % 9), as_=8 + (n % 7),
                         hst=4 + (n % 5), ast=3 + (n % 4),
                         hc=5 + (n % 6), ac=4 + (n % 5),
                         hy=1 + (n % 4), ay=1 + (n % 3))
        out.append(Match(div="X1", date=day + datetime.timedelta(days=n * 2),
                         time="15:00", home=h, away=a, fthg=hg, ftag=ag, **stats))
    return out


full = LeagueModel(season(True), datetime.date(2026, 6, 1))
pred = full.predict("T0", "T3")
groups = {r["group"] for r in pred["rows"]}
for want in ("Shots", "Shots on Target", "Bookings", "Corners",
             "GG and Over 2.5", "Both Teams To Score"):
    check(f"a league with the columns offers {want}", want in groups, sorted(groups))
check("expected shots is a real number",
      pred.get("exp_shots", 0) > 0, pred.get("exp_shots"))
check("expected shots on target is a real number",
      pred.get("exp_sot", 0) > 0, pred.get("exp_sot"))
check("shots on target never exceeds shots",
      pred["exp_sot"] < pred["exp_shots"],
      (pred["exp_sot"], pred["exp_shots"]))

# The Denmark / Switzerland case: no stat columns at all.
bare_model = LeagueModel(season(False), datetime.date(2026, 6, 1))
bgroups = {r["group"] for r in bare_model.predict("T0", "T3")["rows"]}
for unwanted in ("Shots", "Shots on Target", "Bookings", "Corners"):
    check(f"a league without the columns does NOT offer {unwanted}",
          unwanted not in bgroups, sorted(bgroups))
check("a league without the columns still offers the goals markets",
      "GG and Over 2.5" in bgroups and "Both Teams To Score" in bgroups,
      sorted(bgroups))
check("no league offers offsides, because no data exists for it",
      not any("offside" in g.lower() for g in groups | bgroups))

print("\n== the model does not offer a market it cannot price ==")
# Every probability must be a real probability, or the odds beside it are fiction.
for r in pred["rows"]:
    p = r["prob"]
    if not (0.0 < p < 1.0):
        check(f"{r['group']} {r['code']} has a usable probability", False, p)
        break
else:
    check("every probability the model offers is strictly between 0 and 1", True)
over_under = {}
for r in pred["rows"]:
    if r["code"].startswith(("SHT", "SOT", "CRD")):
        over_under.setdefault(r["code"], {})[r["sel"]] = r["prob"]
check("over and under a line are complements",
      all(abs(sum(s.values()) - 1.0) < 1e-9 for s in over_under.values()),
      over_under)

print("\n== the hit rate counts ONE side of each market ==")
# The bug this section exists for. Scoring every selection of a mutually
# exclusive set pins the rate at 50% (two outcomes) or 33% (three), whatever
# the model is worth. The scorecard must score the model's own pick instead.
ms = season(True)
model = LeagueModel(ms, ms[-1].date)
m0 = ms[-1]
rec = SC.score_match(model, m0)
check("a scored match is produced", rec is not None)
if rec:
    codes_all = {p["code"] for p in rec["picks"]}
    codes_scored = {p["code"] for p in rec["scored"]}
    check("every priced prediction is listed",
          len(rec["picks"]) >= len(rec["scored"]), (len(rec["picks"]), len(rec["scored"])))
    check("one scored pick per market code",
          len(codes_scored) == len(rec["scored"]), (codes_scored, len(rec["scored"])))
    check("the scored pick is the model's highest-rated one for its market",
          all(p["prob"] == max(q["prob"] for q in rec["picks"] if q["code"] == p["code"])
              for p in rec["scored"]))
    check("won plus lost equals the number of scored picks",
          rec["won"] + rec["lost"] == len(rec["scored"]),
          (rec["won"], rec["lost"], len(rec["scored"])))
    check("every listed pick carries a tick or a cross",
          all(p["result"] in ("Won", "Lost") for p in rec["picks"]))
    check("the actual match figures are reported where known",
          rec["actual"]["shots"] == m0.hs + m0.as_, rec["actual"])
    check("no market is scored twice into the totals",
          rec["won"] + rec["lost"] <= len(rec["picks"]))

print("\n== a hit rate is not pinned by construction ==")
# Demonstrate the arithmetic rather than assert it. Each market is offered as a
# mutually exclusive pair - Over and Under, Yes and No - so whatever the model
# believes, exactly one of the two wins. Count them both and the rate is 50%
# before the model has been consulted at all. This is exactly what the first
# run of the scorecard produced: 50.0% for Corners, Bookings, Shots, Shots on
# Target, Team Goals and Total Goals, every one of them identical.
#
# Over / Under, four matches, the model could be right or wrong about all four
# and the number would not move.
for label, model_says_over in (("model right every time", True),
                               ("model wrong every time", False),
                               ("model right half the time", None)):
    outcomes = []
    for i in range(4):
        over = (i < 2) if model_says_over is None else model_says_over
        actual_over = (i % 2 == 0)
        outcomes.append(("Won" if over == actual_over else "Lost"))
        outcomes.append("Lost" if over == actual_over else "Won")
    rate = sum(1 for o in outcomes if o == "Won") / len(outcomes)
    check(f"counting both sides is 50% even when the {label}",
          abs(rate - 0.5) < 1e-9, rate)
check("so the scorecard reports both figures",
      all(k in SC.summarise([]) for k in ("hitRate", "topPickRate", "scoredPicks",
                                          "listedPicks", "byGroup", "note")))
empty = SC.summarise([])
check("no matches means no hit rate, not zero",
      empty["hitRate"] is None and empty["count"] == 0)
check("the note explains why one pick per market is counted",
      "exclusive" in empty["note"].lower())

print("\n== leagues without stats settle honestly end to end ==")
bare_rec = SC.score_match(bare_model, season(False)[-1])
check("a match from a no-stats league still scores", bare_rec is not None)
if bare_rec:
    scored_groups = {p["group"] for p in bare_rec["scored"]}
    check("its shots and booking predictions are absent, not wrong",
          not (scored_groups & {"Shots", "Shots on Target", "Bookings"}),
          scored_groups)
    check("its goals-based predictions are present",
          "GG and Over 2.5" in scored_groups, scored_groups)
    check("its undecidable count is recorded",
          bare_rec["skipped"] > 0, bare_rec["skipped"])

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print("ALL PASS")
