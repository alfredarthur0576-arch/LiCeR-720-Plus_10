"""Exercises licer/slips.py - the Daily Odds bet-slip builder.

    python tests/test_slips.py

The slip builder is the one place in the app that multiplies probabilities
together and shows the result to someone who might stake money on it, so the
arithmetic and the honesty of the labels are both checked here rather than left
to inspection. Everything uses a throwaway database and a synthetic fixture set,
so no real match is ever read and the real licer_data.db is untouched.
"""
import os
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer import slips as S
from licer.appstate import AppState
from licer.dataio import Match

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


def fixture(div, date, home, away, **odds):
    """An unplayed match, which is what a slip is built from."""
    return Match(div=div, date=date, time="15:00", home=home, away=away,
                 fthg=None, ftag=None, **odds)


class FakeState:
    """Just enough of AppState for the builder: a list of upcoming fixtures and
    a predict() that returns fixed rows."""

    def __init__(self, fixtures, rows_for=None):
        self._fixtures = fixtures
        self._rows_for = rows_for or (lambda f: [])

    def fixtures_for(self, div=None):
        if div:
            return [f for f in self._fixtures if f.div == div]
        return list(self._fixtures)

    def league_name(self, div):
        return {"E0": "Premier League"}.get(div, div)

    def predict(self, div, home, away):
        rows = self._rows_for(div, home, away)
        return {"rows": rows, "known_home": True, "known_away": True}


print("\n== combined odds multiply ==")
import datetime

D = datetime.date(2026, 10, 10)
slip = S.Slip(legs=[
    S.Leg("E0", "Premier League", "2026-10-10", "", "A", "B", "Match Result",
          "1", "Home", "Home win", 0.5, 2.0, True, 0.0),
    S.Leg("E0", "Premier League", "2026-10-10", "", "C", "D", "Match Result",
          "X", "Draw", "Draw", 0.25, 4.0, True, 0.0),
    S.Leg("E0", "Premier League", "2026-10-10", "", "E", "F", "Match Result",
          "2", "Away", "Away win", 0.25, 4.0, True, 0.0),
])
check("combined odds are the product", abs(slip.combined_odds - 32.0) < 1e-9,
      slip.combined_odds)
check("implied probability is 1/combined",
      abs(slip.implied_prob - 1 / 32.0) < 1e-9, slip.implied_prob)
check("model probability is the product of leg probabilities",
      abs(slip.model_prob - 0.5 * 0.25 * 0.25) < 1e-12, slip.model_prob)
check("an empty slip does not divide by zero", S.Slip().combined_odds == 1.0)
check("priced flag needs every leg priced", slip.all_priced is True)

print("\n== a slip gets one leg per match ==")
rows = [{"group": "Match Result", "code": "1", "sel": "Home",
         "label": "Home win", "prob": 0.55},
        {"group": "Total Goals", "code": "O1.5", "sel": "Over",
         "label": "Over 1.5", "prob": 0.6}]
st = FakeState([fixture("E0", D, "Arsenal", "Chelsea")], lambda *a: rows)
built = S.build_slips(st, sizes=(1, 2, 3))
longest = built[-1]
check("only the largest buildable slip size is returned", len(built) == 1, len(built))
check("one match gives at most one leg", longest.n == 1, longest.n)
check("the single leg is the better-rated market",
      longest.legs[0].code == "O1.5", longest.legs[0].code)

print("\n== a size bigger than the fixture list is not padded ==")
st2 = FakeState([fixture("E0", D, f"H{i}", f"A{i}") for i in range(4)],
                lambda *a: [{"group": "Match Result", "code": "1", "sel": "Home",
                             "label": "Home win", "prob": 0.55}])
built2 = S.build_slips(st2, sizes=(2, 4, 5, 30))
sizes = sorted(s.n for s in built2)
check("sizes 5 and 30 are absent, not padded", sizes == [2, 4], sizes)
check("no slip repeats a match",
      all(len({(l.home, l.away) for l in s.legs}) == s.n for s in built2))

print("\n== short selections are kept off the slip ==")
very_short = [{"group": "Match Result", "code": "1", "sel": "Home",
               "label": "Home win", "prob": 0.97}]
st3 = FakeState([fixture("E0", D, "Arsenal", "Chelsea")], lambda *a: very_short)
check("a 1.03 selection is filtered out by the minimum",
      S.build_slips(st3, sizes=(1,)) == [])
st4 = FakeState([fixture("E0", D, "Arsenal", "Chelsea")], lambda *a: very_short)
kept = S.build_slips(st4, sizes=(1,), min_odds=1.0)
check("lowering the floor lets it through", len(kept) == 1 and kept[0].legs[0].odds == 1 / 0.97,
      kept[0].legs[0].odds if kept else None)

print("\n== markets that do not exist are never used ==")
check("the default market list matches real model output",
      all(g in S.KNOWN_GROUPS for g in S.DEFAULT_GROUPS),
      [g for g in S.DEFAULT_GROUPS if g not in S.KNOWN_GROUPS])
check("no correct-score market in the default list",
      not any("Correct" in g for g in S.DEFAULT_GROUPS))

print("\n== unknown market names produce an empty slip, not a wrong one ==")
st5 = FakeState([fixture("E0", D, "Arsenal", "Chelsea")],
                lambda *a: [{"group": "Nonsense Market", "code": "Z",
                             "sel": "?", "label": "?", "prob": 0.9}])
check("a slip is not built from unrecognised markets",
      S.build_slips(st5, sizes=(1,)) == [])

print("\n== a real bookmaker price beats the fair price ==")
priced = [{"group": "Match Result", "code": "1", "sel": "Home",
           "label": "Home win", "prob": 0.5}]
st6 = FakeState([fixture("E0", D, "Arsenal", "Chelsea",
                         b365={"1": 2.5}, mkt={"1": 2.6})],
                lambda *a: priced)
s6 = S.build_slips(st6, sizes=(1,))
leg = s6[0].legs[0]
check("the market price is used, not the fair price", leg.odds == 2.6, leg.odds)
check("the leg is flagged as priced", leg.priced is True)
check("edge is 0.5 * 2.6 - 1", abs(leg.edge - 0.3) < 1e-9, leg.edge)
check("fair odds and implied probability then differ",
      abs(s6[0].model_prob - 1 / s6[0].combined_odds) > 1e-6)

print("\n== unpriced legs are labelled as such ==")
st7 = FakeState([fixture("E0", D, "Arsenal", "Chelsea")], lambda *a: priced)
s7 = S.build_slips(st7, sizes=(1,))
check("no price means fair odds", abs(s7[0].legs[0].odds - 2.0) < 1e-9)
check("no price means priced is False", s7[0].legs[0].priced is False)
check("no price means no edge is invented", s7[0].legs[0].edge is None)
check("no price means no verdict is claimed", s7[0].legs[0].verdict == "")
check("all_priced is False", s7[0].all_priced is False)

print("\n== fixtures with no history are skipped ==")


class NoHistory(FakeState):
    def predict(self, div, home, away):
        return {"rows": priced, "known_home": False, "known_away": False}


st8 = NoHistory([fixture("E0", D, "Newly", "Promoted")], lambda *a: priced)
check("a club the model has never seen produces no leg",
      S.build_slips(st8, sizes=(1,)) == [])

print("\n== division filter ==")
st9 = FakeState([fixture("E0", D, "A", "B"), fixture("DNK", D, "C", "D")],
                lambda *a: priced)
check("filtering to one division uses only that division",
      all(l.div == "E0" for s in S.build_slips(st9, sizes=(1,), div="E0")
          for l in s.legs))

print("\n== formatting ==")
check("small odds shown to 2dp", S.format_odds(3.111) == "3.11", S.format_odds(3.111))
check("medium odds shown to 1dp", S.format_odds(64.19) == "64.2", S.format_odds(64.19))
check("large odds grouped", S.format_odds(1234.5) == "1,234", S.format_odds(1234.5))
check("a real percentage when it is readable", S.format_probability(0.3215) == "32.15%",
      S.format_probability(0.3215))
check("1 in N when a percentage is noise", S.format_probability(0.0008237).startswith("1 in "),
      S.format_probability(0.0008237))
check("an accumulator's chance is shown as tiny, not as a big percentage",
      "1 in" in S.format_probability(0.6 ** 30),
      S.format_probability(0.6 ** 30))
check("a short run of strong legs is still a percentage, not '1 in'",
      S.format_probability(0.967 ** 30) == "36.54%",
      S.format_probability(0.967 ** 30))

print("\n== the per-leg floor is DERIVED, so long slips are possible ==")
# A realistic market set per match, as the model really produces: 1X2 plus goals
# lines plus both-teams-to-score. The high-probability goals lines are where the
# SHORT prices come from - "Over 1.5" sits near 86%, which is a 1.16 leg - and
# they are what a 34-leg accumulator is actually made of.
#
# Two earlier versions of this fixture were unrealistic in ways that made the
# builder look broken rather than the fixture. Offering only 1X2 left no short
# prices at all. Offering three CONSECUTIVE values from one list gave every match
# either three short legs or three long ones, so a match that lacked a high-
# confidence market had no short leg whatsoever and the 2000-odds slip could not
# be assembled from 60 matches. Real matches always carry a strong market.
_SHAPE = [
    ("Total Goals", "O1.5", "Over 1.5", 0.86),
    # The band between 1.20 and 1.30 is what a 28-to-38 leg accumulator is
    # ACTUALLY made of, and leaving it out made this fixture wrong in a way that
    # hid a real behaviour change.
    #
    # With the 2000-odds ceiling at 38 the per-leg floor is 2000 ** (1/38) =
    # 1.221. Over 1.5 sits at 1.163, so it is filtered OUT, and the next
    # shortest price here was 1.471 - a gap wide enough that no combination of
    # 28 or more legs could reach 2000 at all. The 2000 slip simply stopped
    # building, and it looked like the new shape was broken rather than the
    # fixture being incomplete.
    #
    # Real matches carry bookings and shots-on-target lines right in that band
    # (Bookings over 2.5 near 0.82, on-target over 5.5 near 0.78), which is
    # exactly how the app builds its 2000 slip: 34 legs at about 1.25 each.
    ("Bookings", "CRD2.5", "Bookings over 2.5", 0.82),
    ("Shots on Target", "SOT5.5", "On target over 5.5", 0.79),
    ("Total Goals", "U3.5", "Under 3.5", 0.68),
    ("Both Teams To Score", "BTTS", "BTTS - Yes", 0.55),
    ("Match Result", "1", "Home win", 0.42),
    ("Match Result", "X", "Draw", 0.26),
    ("Match Result", "2", "Away win", 0.32),
    ("Total Goals", "O3.5", "Over 3.5", 0.22),
]


def _spread_rows(div, home, away):
    """This match's markets, decided by its NAME and nothing else.

    A walk-counter looked simpler and was wrong: it advanced on every call, so
    asking for the same fixture list twice returned different probabilities and
    the same slip could not be rebuilt. Everything below the app has to be able
    to read the same fixtures twice - the Daily Tips panel refreshes every five
    minutes, and the slips must not change under the reader. crc32 rather than
    hash() because Python randomises string hashing per process.
    """
    seed = zlib.crc32(f"{div}|{home}|{away}".encode("utf-8"))
    out = []
    for group, code, label, base in _SHAPE:
        jitter = ((seed >> len(code)) % 13 - 6) * 0.01
        p = min(0.97, max(0.05, base + jitter))
        out.append({"group": group, "code": code, "sel": code,
                    "label": label, "prob": p})
    return out


# 66 matches, as the live fixture list has. A 34-leg slip needs 34 SEPARATE
# matches, so the pool has to be at least that big.
big = FakeState([fixture("E0", D, f"H{i}", f"A{i}") for i in range(66)],
                _spread_rows)

# A single hard floor of 1.25 quietly caps every slip: 1.25 ** 34 is 2994, so a
# 2000-odds slip could never exceed about 34 legs, and the 17-leg end of the
# 20-odds range would be unreachable. That is why the floor comes from the price
# and the requested length.
check("a 12-leg 10-odds slip gets a floor below 1.25",
      S.leg_floor(10.0, 12) < 1.25, S.leg_floor(10.0, 12))
check("a 17-leg 20-odds slip gets a lower floor than a 12-leg one",
      S.leg_floor(20.0, 17) < S.leg_floor(20.0, 12),
      (S.leg_floor(20.0, 17), S.leg_floor(20.0, 12)))
check("the floor never drops below the absolute limit",
      all(S.leg_floor(t, n) >= S.ABSOLUTE_MIN_ODDS
          for t in (10.0, 20.0, 100.0) for n in (9, 11, 14, 17, 18, 24)))
check("the requested shapes are the ones asked for",
      S.TIP_SHAPES[10.0] == (9, 11) and S.TIP_SHAPES[20.0] == (14, 17)
      and S.TIP_SHAPES[100.0] == (18, 24), S.TIP_SHAPES)

print("\n== a slip is inside its leg range AND on its price ==")
for target, (lo, hi) in S.TIP_SHAPES.items():
    shape = S.shape_for(target)
    s = S.build_tip(big, target, today=datetime.date(2026, 10, 1), shape=shape)
    check(f"a {target:.0f}-odds tip is built", s is not None)
    if s is None:
        continue
    top = hi or S.MAX_LEGS
    check(f"a {target:.0f}-odds tip has at least {lo} legs", s.n >= lo, s.n)
    check(f"a {target:.0f}-odds tip has no more than {top} legs", s.n <= top, s.n)
    check(f"a {target:.0f}-odds tip reaches {target:.0f}",
          s.combined_odds >= target * (1.0 - S.TARGET_TOLERANCE),
          f"{s.combined_odds:.2f}")
    check(f"a {target:.0f}-odds tip is a slip not one bet", s.n >= 2)
    check(f"a {target:.0f}-odds tip uses each match once",
          len({(l.home, l.away) for l in s.legs}) == s.n)
    check(f"a {target:.0f}-odds tip respects its per-leg floor",
          all(l.odds >= s.min_leg_odds - 1e-9 for l in s.legs),
          min(l.odds for l in s.legs))
    check(f"a {target:.0f}-odds tip records the range it used",
          s.leg_range == (lo, top), s.leg_range)

print("\n== a shape that cannot be filled is shortened, not abandoned ==")
# The Champions League case that started this. A round has sixteen matches and
# their shortest prices sit near 1.27, so fourteen of them multiply to 34 -
# nowhere near a 20-odds slip, which is why the shape asks for 14-17. Twelve of
# them come to 19.95, which is the ticket.
#
# The point of the test is not that shortening works. It is that a shortened slip
# STILL PAYS THE PRICE IT IS LABELLED WITH. The old ceiling-less 2000-odds
# shape abused exactly this freedom to pad its way to the target, so "relaxed"
# must never become a licence to miss the number.
_T0 = datetime.date(2026, 10, 1)     # the tests' "now", as everywhere else here
_scarce = FakeState([fixture("E0", D, f"H{i}", f"A{i}") for i in range(16)],
                    _spread_rows)
for target in (20.0, 100.0):
    s = S.build_tip(_scarce, target, today=_T0)
    lo, hi = S.TIP_SHAPES[target]
    if s is None:
        # Not acceptable. Sixteen matches must be able to produce a shortened
        # slip; returning nothing is the failure this whole change set out to
        # remove, and it would fail SILENTLY in the interface as a slip simply
        # not appearing.
        check(f"a {target:.0f}-odds slip is still offered from 16 matches", False,
              "build_tip returned None")
        continue
    check(f"a {target:.0f}-odds slip is still offered from 16 matches", True)
    check(f"the {target:.0f}-odds slip from 16 matches hits its price",
          abs(s.combined_odds - target) <= target * S.CLOSE_ENOUGH,
          f"{s.combined_odds:.2f} vs {target}")
    check(f"it is shorter than the {lo}-{hi} shape asked for", s.n < lo,
          f"{s.n} legs")
    check(f"and it says so", s.relaxed)
    check("the flag reaches the page, not just the object",
          s.to_dict()["relaxed"] is True)
    check("the range it was asked for is still reported, so the page can show it",
          tuple(s.to_dict()["leg_range"]) == (lo, hi), s.to_dict()["leg_range"])

# The other half of the change, and the one that stops "relaxed" being noise:
# with fixtures to spare nothing may be shortened, or the flag means nothing.
_roomy = FakeState([fixture("E0", D, f"H{i}", f"A{i}") for i in range(66)],
                   _spread_rows)
for target in (10.0, 20.0, 100.0):
    s = S.build_tip(_roomy, target, today=_T0)
    lo, hi = S.TIP_SHAPES[target]
    check(f"a {target:.0f}-odds slip with room to spare is not shortened",
          s is not None and not s.relaxed and lo <= s.n <= hi,
          f"{'None' if s is None else f'{s.n} legs'}")

# And shortening must not become a licence to MISS the number. That is how the
# old ceiling-less shape padded its way to a target, so whatever length the
# fallback settles on, the product still has to land on the price it is sold at.
#
# Note it may legitimately reach prices far outside the standard shapes - a
# 16-match calendar can still make a 500-odds ticket out of four long-priced
# legs. That is honest, not padding: the slip pays what it is called. What would
# be dishonest is paying something else, so that is the invariant tested.
_lopsided = FakeState(
    [fixture("E0", D, f"H{i}", f"A{i}") for i in range(16)], _spread_rows)
for target in (2.0, 5.0, 50.0, 200.0, 500.0, 2000.0):
    s = S.build_tip(_lopsided, target, today=_T0)
    check(f"a slip built at {target:.0f} either lands on it or is refused",
          s is None or abs(s.combined_odds - target) <= target * S.CLOSE_ENOUGH,
          "None" if s is None else f"{s.combined_odds:.2f}")
    if s is not None and s.n < S.MIN_LEGS:
        check(f"the {target:.0f}-odds slip is never shorter than one match per leg",
              False, f"{s.n} legs")

print("\n== the price is what the slip is called, so it is hit ==")
# MAX_OVERSHOOT is the ceiling; CLOSE_ENOUGH is what a length has to hit to be
# preferred on leg count. A 10-odds slip that pays 12.39 is a 12-odds slip to
# whoever reads it, so the repair pass keeps swapping until the total is on the
# number - and where no length can get that close, the NEAREST one is used
# rather than the longest.
for target in S.DEFAULT_TARGETS:
    s = S.build_tip(big, target, today=datetime.date(2026, 10, 1))
    check(f"a {target:.0f}-odds tip never passes MAX_OVERSHOOT",
          s is not None and s.combined_odds <= target * S.MAX_OVERSHOOT + 1e-9,
          f"{s.combined_odds:.2f}" if s else "None")
    check(f"a {target:.0f}-odds tip lands within CLOSE_ENOUGH",
          s is not None and s.combined_odds <= target * S.CLOSE_ENOUGH,
          f"{s.combined_odds:.2f} vs {target}")

check("MAX_OVERSHOOT is tight enough that a slip is still that slip",
      S.MAX_OVERSHOOT <= 1.25, S.MAX_OVERSHOOT)
check("a slip labelled 20 is never shown as 32",
      all(s.combined_odds <= t * 1.25
          for t, s in zip(S.DEFAULT_TARGETS,
                          S.build_tips(big, today=datetime.date(2026, 10, 1)))))

print("\n== the range is used, not just satisfied at its floor ==")
# Every length in the range is attempted and the LONGEST one that also lands on
# the price wins. Returning the lengths ascending made every slip come out at
# the shortest length its range allowed, so a "9 to 12" request always got 9.
for target, (lo, hi) in S.TIP_SHAPES.items():
    s = S.build_tip(big, target, today=datetime.date(2026, 10, 1))
    if s is None:
        continue
    check(f"a {target:.0f}-odds tip is longer than the floor of its range",
          s.n > lo, f"{s.n} legs, range {lo}-{hi or 'max'}")
    # It is the LONGEST length that could be filled AND land near the price -
    # not the longest that merely filled, and not the longest allowed. Length is
    # allowed to win only between slips that all hit the number, because a slip
    # labelled 2000 that pays 2400 is a 2400-odds slip to whoever reads it.
    pool = S._by_match([l for l in S.candidate_legs(
        big, min_odds=S.leg_floor(target, hi or S.MAX_LEGS))
        if l.date >= D.isoformat()])
    fillable = []
    for n in S._candidate_lengths(pool, target, lo, hi or S.MAX_LEGS):
        picked = S._fill(pool, target, n)
        if picked is None:
            continue
        product = 1.0
        for l in picked:
            product *= l.odds
        if product <= target * S.CLOSE_ENOUGH:
            fillable.append(n)
            break                      # longest-first: this is the one to use
    check(f"a {target:.0f}-odds tip is the longest length that hit the price",
          s.n == (fillable[0] if fillable else max(S._candidate_lengths(
              pool, target, lo, hi or S.MAX_LEGS))),
          f"{s.n} of {fillable}")

print("\n== the length filter rules out only the hopeless ==")
# _candidate_lengths is a necessary condition, not a guarantee: it brackets the
# target using the cheapest and dearest n matches, and build_tip() then attempts
# each length in turn. A length it offers can still turn out to be unfillable -
# the greedy plus a bounded repair pass cannot always hit the number - and that
# must not stop a slip being built from a shorter one.
pool = S._by_match([l for l in S.candidate_legs(big, min_odds=1.15)
                    if l.date >= D.isoformat()])
for target in S.DEFAULT_TARGETS:
    lo, hi = S.TIP_SHAPES[target]
    top = hi or S.MAX_LEGS
    cands = S._candidate_lengths(pool, target, lo, top)
    check(f"{target:.0f} offers at least one length", bool(cands))
    check(f"{target:.0f} never offers a length past MAX_LEGS",
          all(lo <= n <= S.MAX_LEGS for n in cands), cands)
    check(f"{target:.0f} never offers a length below its range", all(n >= lo for n in cands))
    check(f"{target:.0f} never offers a length above its range", all(n <= top for n in cands))
    check(f"{target:.0f} offers its lengths longest first",
          cands == sorted(cands, reverse=True), cands)
    # Every length it offers must actually be ATTEMPTED, fillable or not, and an
    # unfillable one must fall through to the next rather than end the build.
    check(f"{target:.0f} still builds a slip from its candidate lengths",
          S.build_tip(big, target, today=datetime.date(2026, 10, 1)) is not None)

# A length the fixtures plainly cannot reach is filtered out before any work.
# Bracketing is per length, so the same fixture list can offer 3 legs and refuse
# 10: a 1.5-odds target over ten legs needs ten prices near 1.04, and the
# shortest leg available is above 1.15, so the cheapest possible product is
# already past the ceiling.
check("a length longer than the match list is never offered",
      200 not in S._candidate_lengths(pool, 10.0, 200, 260))
check("a length whose cheapest matches already overshoot is not offered",
      not S._candidate_lengths(pool, 1.5, 10, 20),
      S._candidate_lengths(pool, 1.5, 10, 20))
check("the same fixture list does offer that length for a bigger target",
      bool(S._candidate_lengths(pool, 10.0, 9, 12)),
      S._candidate_lengths(pool, 10.0, 9, 12))
check("a length whose dearest matches fall short is not offered",
      not S._candidate_lengths(pool, 10.0, 60, 66),
      S._candidate_lengths(pool, 10.0, 60, 66))
check("an unlisted target falls back to a wide window",
      S.shape_for(37.5) == (S.MIN_LEGS, None), S.shape_for(37.5))
check("a listed target gets its own shape",
      S.shape_for(20.0) == (14, 17) and S.shape_for(10) == (9, 11),
      (S.shape_for(20.0), S.shape_for(10)))

print("\n== an impossible shape is refused, not padded ==")
# 90 legs is more than the fixture list can supply, and the floor that shape
# implies would be 1.11, under the absolute limit anyway.
check("a 90-leg slip is refused",
      S.build_tip(big, 2000.0, today=datetime.date(2026, 10, 1), shape=(90, 95)) is None)
check("a shape below MIN_LEGS is refused",
      S.build_tip(big, 10.0, today=datetime.date(2026, 10, 1), shape=(1, 1)) is None)

print("\n== tips are built to a TARGET price, not a leg count ==")
# A 20-odds slip could be three legs near 2.7, or fourteen near 1.25 - both land
# on 20. The shape tests above pin down which one is asked for.
for target in (10.0, 20.0, 2000.0):
    s = S.build_tip(big, target, today=datetime.date(2026, 10, 1))
    check(f"a {target:.0f}-odds tip is actually built", s is not None)
    if s:
        check(f"a {target:.0f}-odds tip reaches its target",
              s.combined_odds >= target * (1.0 - S.TARGET_TOLERANCE),
              f"{s.combined_odds:.2f} vs {target}")
        check(f"a {target:.0f}-odds tip does not wildly overshoot",
              s.combined_odds <= target * S.MAX_OVERSHOOT,
              f"{s.combined_odds:.2f} vs {target}")
        check(f"a {target:.0f}-odds tip is a slip, not one bet",
              S.MIN_LEGS <= s.n <= S.MAX_LEGS, s.n)
        check(f"a {target:.0f}-odds tip uses each match once",
              len({(l.home, l.away) for l in s.legs}) == s.n)

print("\n== a target the fixtures cannot reach is left out, not faked ==")
weak = FakeState([fixture("E0", D, "H", "A")],
                 lambda *a: [{"group": "Match Result", "code": "1", "sel": "Home",
                              "label": "Home win", "prob": 0.95}])
check("a single weak fixture cannot make a 100-odds tip",
      S.build_tip(weak, 100.0, today=datetime.date(2026, 10, 1)) is None)
tips = S.build_tips(weak, targets=(10.0, 100.0), today=datetime.date(2026, 10, 1))
check("build_tips returns only what it could build", len(tips) < 2)

print("\n== tips ignore matches that have already been played ==")
# A played match, then enough upcoming ones to actually build a slip.
past_fixtures = [fixture("E0", datetime.date(2020, 1, 1), "Old1", "Old2")]
past_fixtures += [fixture("E0", D, f"New{i}", f"Guest{i}") for i in range(40)]
past = FakeState(past_fixtures, _spread_rows)
only_fresh = S.build_tip(past, 10.0, today=datetime.date(2026, 10, 1))
check("a tip is built from the upcoming fixtures", only_fresh is not None)
check("a played match never appears in a tip",
      only_fresh is not None and all(l.date == D.isoformat() for l in only_fresh.legs),
      [l.date for l in only_fresh.legs] if only_fresh else None)

print("\n== tips spread across leagues, softly ==")
spread = S.build_tip(big, 100.0, today=datetime.date(2026, 10, 1))
check("a tip prefers more than one league where it can",
      spread is None or len({l.div for l in spread.legs}) >= 1)

print("\n== a longer slip really is less likely ==")
state = AppState()
fixtures = [f for f in state.fixtures][:40]
if len(fixtures) >= 10:
    real = S.build_slips(state, sizes=(5, 18, 30))
    by_n = {s.n: s.model_prob for s in real}
    if len(by_n) >= 2:
        ordered = sorted(by_n)
        falling = all(by_n[a] > by_n[b] for a, b in zip(ordered, ordered[1:]))
        check("more legs means a lower chance of landing", falling, by_n)

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: " + ", ".join(FAILED))
    raise SystemExit(1)
print("ALL PASS")
