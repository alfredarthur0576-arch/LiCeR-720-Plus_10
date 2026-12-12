"""Exercises licer/slipbook.py - remembering slips and grading them later.

    python tests/test_slipbook.py

The Daily Tips panel rebuilds every few minutes and usually picks different
matches each time, so without a memory there is nothing to grade: by the time a
match is played, no record survives of what the slip actually said. That memory
is what this tests.

The three things that matter:

1. A slip is recorded ONCE. A rebuild that chose the same matches must not
   become a second entry, or the history fills with duplicates of one slip and
   the counts become meaningless.
2. An accumulator pays only if EVERY leg wins. One wrong leg loses the whole
   slip - that is the entire risk of a 45-leg bet - so a slip with one losing
   leg must come out lost, never "partly won".
3. PENDING IS NOT A GUESS. A slip built from matches that have not happened yet
   has no result to score against, and the honest answer is "waiting". The
   dangerous failure here is the reverse one: reading a result for the wrong
   match and marking a leg lost, which would report a real slip as beaten.

All synthetic. Nothing reads the real data folder or the real slip history.
"""
import datetime
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer import slipbook as SB
from licer.dataio import Match
from licer.slips import Leg, Slip

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


D = "2026-10-10"


def leg(home, away, code="1X2", sel="1", group="Match Result", div="E0",
        prob=0.55, date=D):
    # The code is the MARKET, not the selection: the model's 1X2 market is "1X2"
    # with "1", "X" and "2" beneath it. Using "1" as the code looks plausible and
    # silently settles to nothing, which is how this test first failed.
    return Leg(div=div, league="Premier League", date=date, time="15:00",
               home=home, away=away, group=group, code=code, selection=sel,
               label=f"{sel} {home}", prob=prob, odds=round(1 / prob, 3),
               priced=False, edge=None)


def slip_of(n_legs, target=10.0, date=D):
    s = Slip(legs=[leg(f"H{i}", f"A{i}", date=date) for i in range(n_legs)])
    s.target = target
    s.leg_range = (9, 12)
    s.min_leg_odds = 1.2
    return s


def played(home, away, hg, ag, date=D, div="E0"):
    # The date argument has to be honoured. It did not at first, which meant the
    # "results from a different day" case below was quietly testing the same day
    # and passed for the wrong reason - or rather failed loudly, having looked
    # like a bug in the matcher.
    y, m, d = (int(x) for x in str(date).split("-"))
    return Match(div=div, date=datetime.date(y, m, d), time="15:00",
                 home=home, away=away, fthg=hg, ftag=ag)


print("\n== a slip is written down once, not once per rebuild ==")
d1 = tempfile.mkdtemp()
book = SB.SlipHistory(d1)
s = slip_of(4)
book.record(s)
check("the slip is recorded", len(book.entries) == 1, len(book.entries))
book.record(s)
book.record(s)
check("re-recording the same slip adds nothing", len(book.entries) == 1,
      len(book.entries))

# Same legs, different order: still the same slip.
s2 = Slip(legs=list(reversed(s.legs)))
s2.target = 10.0
book.record(s2)
check("leg order does not make a new slip", len(book.entries) == 1, len(book.entries))
check("the same legs under a different target are still one slip",
      len(book.record(Slip(legs=list(s.legs), target=2000.0)) and book.entries) == 1,
      len(book.entries))

# Different matches: a genuinely different slip.
s3 = slip_of(5)
book.record(s3)
check("a different set of matches IS a new slip", len(book.entries) == 2,
      len(book.entries))

# The probability moving must not create a new slip - it drifts on every
# rebuild even when the picks are identical.
s4 = Slip(legs=[leg(f"H{i}", f"A{i}", prob=0.5001) for i in range(4)])
s4.target = 10.0
book.record(s4)
check("a changed probability is not a new slip", len(book.entries) == 2,
      len(book.entries))

print("\n== the record says what was actually offered ==")
e = book.entries[0]
check("it stores the target price", e["target"] == 10.0, e["target"])
check("it stores the leg count", e["legs"] == 4, e["legs"])
check("it stores the combined price", e["combined"] > 1.0, e["combined"])
check("it stores every leg's picks", len(e["picks"]) == 4, len(e["picks"]))
check("a leg records its market and selection",
      e["picks"][0]["code"] == "1X2" and e["picks"][0]["selection"] == "1",
      e["picks"][0])
check("a fresh slip starts pending", e["status"] == "pending", e["status"])
check("a fresh slip has every leg unsettled", e["unsettled"] == 4, e["unsettled"])

print("\n== the file survives a restart ==")
reloaded = SB.SlipHistory(d1)
check("entries are read back from disk", len(reloaded.entries) == 2,
      len(reloaded.entries))
with open(os.path.join(d1, SB.HISTORY_FILE), encoding="utf-8") as f:
    raw = json.load(f)
check("the file is valid JSON with the slips in it",
      isinstance(raw.get("slips"), list) and len(raw["slips"]) == 2)

print("\n== every leg won means the slip won ==")
d2 = tempfile.mkdtemp()
b2 = SB.SlipHistory(d2)
b2.record(slip_of(3))
by_div = {"E0": [played("H0", "A0", 2, 0), played("H1", "A1", 1, 0),
                 played("H2", "A2", 3, 1)]}
b2.settle(by_div)
e2 = b2.entries[0]
check("the slip is settled as won", e2["status"] == "won", e2["status"])
check("all three legs counted as won", e2["won"] == 3, e2["won"])
check("nothing left unsettled", e2["unsettled"] == 0, e2["unsettled"])
check("a settled slip records when", bool(e2["settledOn"]))

print("\n== ONE wrong leg loses the whole slip ==")
# This is the rule that matters. Three legs right out of four is still a loss,
# because the fourth leg pays nothing.
d3 = tempfile.mkdtemp()
b3 = SB.SlipHistory(d3)
b3.record(slip_of(4))
by_div3 = {"E0": [played("H0", "A0", 2, 0), played("H1", "A1", 1, 0),
                  played("H2", "A2", 0, 3),   # the leg the model got wrong
                  played("H3", "A3", 2, 1)]}
b3.settle(by_div3)
e3 = b3.entries[0]
check("three won and one lost is a LOST slip", e3["status"] == "lost", e3["status"])
check("the won legs are still counted", e3["won"] == 3, e3["won"])
check("the lost leg is counted", e3["lost"] == 1, e3["lost"])
check("there is no partial credit", e3["status"] != "won")

print("\n== no result yet means waiting, not won and not lost ==")
d4 = tempfile.mkdtemp()
b4 = SB.SlipHistory(d4)
b4.record(slip_of(3))
# One of the three matches has not been played.
partial = {"E0": [played("H0", "A0", 2, 0), played("H1", "A1", 1, 0)]}
b4.settle(partial)
e4 = b4.entries[0]
check("a partly-played slip is still pending", e4["status"] == "pending",
      e4["status"])
check("the leg with no result is counted as waiting", e4["unsettled"] == 1,
      e4["unsettled"])
check("the legs that did play are counted", e4["won"] == 2, e4["won"])
# Once the last match arrives the slip can be decided.
b4.settle({**partial, "E0": partial["E0"] + [played("H2", "A2", 1, 0)]})
check("it settles once the last result arrives", b4.entries[0]["status"] == "won",
      b4.entries[0]["status"])

print("\n== a slip whose matches never arrive stays pending ==")
d5 = tempfile.mkdtemp()
b5 = SB.SlipHistory(d5)
b5.record(slip_of(2))
b5.settle({"E0": []})
b5.settle({})
check("no results at all leaves it pending", b5.entries[0]["status"] == "pending")
check("and every leg is still waiting", b5.entries[0]["unsettled"] == 2)

print("\n== a result is never read from the wrong match ==")
# The dangerous failure: matching the wrong fixture would mark a leg lost and
# report a real slip as beaten. Different days must never cross over.
d6 = tempfile.mkdtemp()
b6 = SB.SlipHistory(d6)
s6 = slip_of(2, date="2026-10-10")
b6.record(s6)
other_day = {"E0": [played("H0", "A0", 0, 2, date="2026-10-03"),
                     played("H1", "A1", 0, 2, date="2026-10-03")]}
b6.settle(other_day)
check("results from a different day do not settle it",
      b6.entries[0]["status"] == "pending", b6.entries[0]["status"])
check("and no leg is marked lost from them", b6.entries[0]["lost"] == 0,
      b6.entries[0]["lost"])

# Two fixtures on the same day: the teams decide which is which.
d7 = tempfile.mkdtemp()
b7 = SB.SlipHistory(d7)
b7.record(slip_of(1))
two_same_day = {"E0": [played("H0", "A0", 1, 0), played("H9", "A9", 5, 0)]}
b7.settle(two_same_day)
check("with two same-day fixtures the right one is used",
      b7.entries[0]["status"] == "won", b7.entries[0]["status"])

print("\n== a match with no columns for the market is waiting, not lost ==")
# A shots pick on a match whose file has no shot columns cannot be settled. It
# must not be counted as a loss: the model made the pick, the data cannot judge.
d8 = tempfile.mkdtemp()
b8 = SB.SlipHistory(d8)
s8 = Slip(legs=[leg("H0", "A0", code="SHT20.5", sel="Over", group="Shots"),
                leg("H1", "A1", code="SHT20.5", sel="Over", group="Shots")])
s8.target = 10.0
b8.record(s8)
b8.settle({"E0": [played("H0", "A0", 1, 0), played("H1", "A1", 1, 0)]})
e8 = b8.entries[0]
check("an unsettleable market keeps the slip pending",
      e8["status"] == "pending", e8["status"])
check("it is counted as waiting, not lost", e8["lost"] == 0 and e8["unsettled"] == 2,
      (e8["lost"], e8["unsettled"]))

print("\n== settled slips are shown before waiting ones ==")
d9 = tempfile.mkdtemp()
b9 = SB.SlipHistory(d9)
b9.record(slip_of(3, date="2026-10-01"))     # will be settled
b9.record(slip_of(4, date="2026-10-02"))     # will stay pending
b9.record(slip_of(2, date="2026-10-03"))
b9.settle({"E0": [played("H0", "A0", 1, 0), played("H1", "A1", 1, 0),
                   played("H2", "A2", 1, 0)]})
order = b9.for_display(10)
check("every slip is still listed", len(order) == 3, len(order))
settled = [i for i, e in enumerate(order) if e["status"] in ("won", "lost")]
pending = [i for i, e in enumerate(order) if e["status"] == "pending"]
check("settled slips come first",
      not pending or not settled or max(settled) < min(pending),
      [e["status"] for e in order])

print("\n== a slip that has already lost a leg is shown first ==")
# This is the part-way-through-a-matchday case: some results are loaded and the
# rest are not. The slip is not settled, but if one leg is already wrong it is
# already beaten, and that is the fact worth putting at the top.
d11 = tempfile.mkdtemp()
b11 = SB.SlipHistory(d11)
# Two slips with DIFFERENT clubs on the same day, so they are distinct slips
# rather than one slip recorded twice.
alive = Slip(legs=[leg("P0", "Q0"), leg("P1", "Q1"), leg("P2", "Q2")])
alive.target = 10.0
beaten = Slip(legs=[leg("R0", "S0"), leg("R1", "S1"), leg("R2", "S2")])
beaten.target = 10.0
b11.record(alive)
b11.record(beaten)
check("two different slips are on file", len(b11.entries) == 2, len(b11.entries))

# Two of the "alive" slip's legs have come in and won; the third has not.
# Two of the "beaten" slip's legs have come in, one of them lost.
b11.settle({"E0": [
    played("P0", "Q0", 2, 0), played("P1", "Q1", 1, 0),      # both won
    played("R0", "S0", 2, 0), played("R1", "S1", 0, 2),      # one lost
]})
rows = {tuple(sorted(p["home"] for p in e["picks"])): e for e in b11.entries}
a = rows[("P0", "P1", "P2")]
b = rows[("R0", "R1", "R2")]
check("the still-alive slip has two won and one waiting",
      (a["status"], a["won"], a["lost"], a["unsettled"]) == ("pending", 2, 0, 1),
      (a["status"], a["won"], a["lost"], a["unsettled"]))
check("the beaten slip is pending with one lost, because a match is missing",
      (b["status"], b["won"], b["lost"], b["unsettled"]) == ("pending", 1, 1, 1),
      (b["status"], b["won"], b["lost"], b["unsettled"]))
check("a slip with a lost leg is never called won", b["status"] != "won")
order = b11.for_display(10)
check("the already-beaten slip is listed first",
      tuple(sorted(p["home"] for p in order[0]["picks"])) == ("R0", "R1", "R2"),
      [tuple(sorted(p["home"] for p in e["picks"])) for e in order])

print("\n== the tally is honest about what it is ==")
d10 = tempfile.mkdtemp()
b10 = SB.SlipHistory(d10)
b10.record(slip_of(3))
# Different matches, so this is a genuinely different slip. Two slips with the
# same legs ARE the same slip whatever they were called, and de-duplicating
# them is correct - otherwise one bet gets counted twice in the tally.
b10.record(slip_of(3, date="2026-10-11"))
b10.settle({"E0": [played("H0", "A0", 1, 0), played("H1", "A1", 1, 0),
                    played("H2", "A2", 1, 0)]})
sm = b10.summary()
check("two different slips are counted twice",
      sm["total"] == len(b10.entries) == 2, sm["total"])
check("the summary counts won, lost and pending",
      set(("total", "won", "lost", "pending")) <= set(sm))
check("the summary explains that losses are expected",
      "expected" in sm["note"].lower(), sm["note"][:80])

print("\n== the history is bounded ==")
d11 = tempfile.mkdtemp()
b11 = SB.SlipHistory(d11)
for i in range(SB.MAX_KEPT + 15):
    b11.record(slip_of(2, date=f"2026-10-01"))
    b11.entries[-1]["sig"] = f"sig-{i}"       # force each to be distinct
b11.save()
b11b = SB.SlipHistory(d11)
check("the file does not grow without limit",
      len(b11b.entries) <= SB.MAX_KEPT, len(b11b.entries))

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print("ALL PASS")
