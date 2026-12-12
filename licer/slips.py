"""
Builds bet slips from UPCOMING fixtures, using the prediction model to choose
each leg.

    from licer.slips import build_slips
    slips = build_slips(state, sizes=(5, 18, 30))

WHAT A SLIP IS HERE
-------------------
A slip is a list of selections on matches that have not been played yet, one
selection per match, plus the combined odds and the probability that all of
them land. Nothing else.

HOW A LEG IS CHOSEN
-------------------
For every upcoming fixture the model produces a probability for each market
(1X2, over/under 2.5, both teams to score, correct score, first half, corners,
cards - whatever that league's data supports). A leg is that probability
against the best available price for the same market.

Where a real price exists, the leg is scored by markets.edge() - expected
profit per unit staked if the model is right. Where no price exists the leg is
still usable, but scored on the model's own confidence instead, and it is
labelled as having no bookmaker price. See the note on prices below.

ONE LEG PER MATCH, ALWAYS
-------------------------
A slip may not hold two selections from the same match. Not because it would
look untidy: "Arsenal to win" and "Arsenal draw no bet" cannot both pay, and on
some pairs they are outright contradictory. Mixing them would inflate the
apparent number of picks while making the slip easier to lose. One match, one
leg.

THE PRICES, HONESTLY
--------------------
fixtures written by tools/fetch_fixtures.py carry NO prices, because
TheSportsDB's event payload has no odds field at all. So today every leg falls
back to FAIR odds - 1 divided by the model's probability - which is what the
selection is worth if the model is right and nothing more. It is not what a
bookmaker would pay, and the slips say so.

Paste a real price on the Predictions page and any fixture that has prices
(real ones from a CSV, or a SportyBet number you type) is used in preference,
with real edge and a real combined price.
"""
import datetime
import math
from dataclasses import dataclass, field
from typing import List, Optional

from .markets import edge, fair_odds

# Markets worth putting in a slip.
#
# These are the exact group names model.py produces, so they are matched
# exactly. Getting one of them wrong silently produces an empty slip rather than
# an error, which is how this list was once wrong.
#
# Left out on purpose: "Correct Score" and "First Half" are fun but a model
# probability for an exact score is the least reliable number it produces, and
# "Team Goals"/"Goals Range" are thin. A slip built from those would be mostly
# noise.
DEFAULT_GROUPS = ("Match Result", "Total Goals", "Both Teams To Score",
                  "Double Chance", "GG and Over 2.5", "Corners", "Bookings",
                  "Shots", "Shots on Target")

# Read from a real prediction, so the names above cannot drift unnoticed.
KNOWN_GROUPS = ("Match Result", "Double Chance", "Total Goals",
                "Both Teams To Score", "GG and Over 2.5", "Team Goals",
                "Goals Range", "Correct Score", "First Half", "Corners",
                "Bookings", "Shots", "Shots on Target")

ONE_LEG_PER_MATCH_NOTE = """
A slip may not hold two selections from the same match. Not because it would
look untidy: "Arsenal to win" and "Arsenal draw no bet" cannot both pay, and on
some pairs they are outright contradictory. Mixing them would inflate the
apparent number of picks while making the slip easier to lose.
"""

# A leg paying less than this is left out of a slip.
#
# Without a bookmaker price there is no edge to measure, so the only honest
# signal left is how confident the model is - and ranking purely by that picks
# the most obvious markets in football. "Over 0.5 goals" comes out at 96% and
# 1.03, and a 30-leg slip of those is a 4.78 shot that is MORE likely to lose
# than a 5-leg slip, because each leg you add is another chance to be wrong. A
# 1.03 selection cannot win enough to be worth a place on a slip, so it is
# dropped. Raise it to be more selective, lower it to include more.
MIN_FAIR_ODDS = 1.25


@dataclass
class Leg:
    div: str
    league: str
    date: str
    time: str
    home: str
    away: str
    group: str
    code: str
    selection: str
    label: str
    prob: float
    odds: float
    priced: bool                       # is that a bookmaker price or fair odds?
    edge: Optional[float] = None
    verdict: str = ""

    def to_dict(self):
        return {
            "div": self.div, "league": self.league,
            "date": self.date, "time": self.time,
            "home": self.home, "away": self.away,
            "group": self.group, "code": self.code,
            "selection": self.selection, "label": self.label,
            "prob": round(self.prob, 4),
            "odds": round(self.odds, 3),
            "priced": self.priced,
            "edge": round(self.edge, 4) if self.edge is not None else None,
            "verdict": self.verdict,
        }


@dataclass
class Slip:
    legs: List[Leg] = field(default_factory=list)
    target: Optional[float] = None     # the price this slip was built to reach
    # The acceptable leg count (min, max) and the shortest leg price used, so the
    # interface can show what was asked for rather than only what was achieved.
    leg_range: Optional[tuple] = None
    min_leg_odds: Optional[float] = None
    # True when this slip is shorter than its own range because the competition
    # asked for could not supply enough matches. It still pays the price it is
    # labelled with - only the shape was bent.
    relaxed: bool = False

    @property
    def n(self):
        return len(self.legs)

    @property
    def per_leg_low(self):
        return min((l.odds for l in self.legs), default=None)

    @property
    def per_leg_high(self):
        return max((l.odds for l in self.legs), default=None)

    @property
    def combined_odds(self):
        o = 1.0
        for l in self.legs:
            o *= l.odds
        return o

    @property
    def implied_prob(self):
        """1 / combined odds: the chance of every leg landing AT THESE PRICES,
        which is what a bookmaker's own margin implies. It is not the model's
        opinion of the chance - the two differ exactly when there is value."""
        o = self.combined_odds
        return (1.0 / o) if o > 0 else None

    @property
    def model_prob(self):
        """The model's own probability that every leg lands - the product of
        the leg probabilities. With fair odds this equals the combined odds
        reciprocal, because they are the same number; with real prices it does
        not, and the gap between the two is the edge."""
        p = 1.0
        for l in self.legs:
            p *= l.prob
        return p

    @property
    def all_priced(self):
        return all(l.priced for l in self.legs)

    def to_dict(self):
        return {
            "legs": [l.to_dict() for l in self.legs],
            "n": self.n,
            "target": self.target,
            "combined_odds": round(self.combined_odds, 3),
            "implied_prob": self.implied_prob,
            "model_prob": round(self.model_prob, 12),
            "all_priced": self.all_priced,
            "best_edge": (max((l.edge for l in self.legs if l.edge is not None),
                              default=None)),
            "leagues": sorted({l.div for l in self.legs}),
            "leg_range": list(self.leg_range) if self.leg_range else None,
            # True when the shape had to be bent because the competition asked
            # for could not supply it - a Champions League round being the case
            # that started this. The slip still pays the number it is labelled
            # with; it is simply shorter than usual.
            "relaxed": bool(self.relaxed),
            "min_leg_odds": round(self.min_leg_odds, 3) if self.min_leg_odds else None,
            "per_leg_low": round(self.per_leg_low, 3) if self.per_leg_low else None,
            "per_leg_high": round(self.per_leg_high, 3) if self.per_leg_high else None,
            # Stable id for "the same set of picks", so the slip book can tell a
            # rebuild that chose the same matches from a genuinely new slip.
            "sig": _signature(self),
        }


def _signature(slip):
    """Order-independent id of a slip's legs. See slipbook.signature."""
    import hashlib
    parts = sorted(f"{l.div}|{l.date}|{l.home}|{l.away}|{l.code}|{l.selection}"
                   for l in slip.legs)
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def _prices_for(fixture):
    """The best available price per market code for one fixture.

    Prefers the market average (Avg columns) over Bet365, because an average of
    several bookmakers is the better estimate of a fair price; falls back to
    Bet365 when a file only has that. Returns {} when the fixture has no odds
    at all, which is the normal case for the fetched fixtures.
    """
    out = {}
    for book in (fixture.mkt, fixture.b365):
        for code, o in (book or {}).items():
            if o and o > 1.0:
                cur = out.get(code)
                # keep the highest price available for that code
                if cur is None or o > cur:
                    out[code] = o
    return out


def candidate_legs(state, div=None, groups=DEFAULT_GROUPS, min_odds=MIN_FAIR_ODDS):
    """Every leg the model would consider, from the upcoming fixtures."""
    legs = []
    for f in state.fixtures_for(div or None):
        try:
            pred = state.predict(f.div, f.home, f.away)
        except Exception:
            continue            # a fixture with no usable history is skipped
        if not pred.get("known_home") or not pred.get("known_away"):
            continue            # the model has never seen one of these clubs
        prices = _prices_for(f)
        for row in pred.get("rows") or []:
            grp = row.get("group") or ""
            if groups and grp not in groups:
                continue
            code = row.get("code") or ""
            prob = row.get("prob")
            if prob is None:
                continue
            price = prices.get(code)
            priced = price is not None
            ods = price if priced else fair_odds(prob)
            if not ods or ods <= 1.0:
                continue
            if ods < min_odds:
                continue        # too short to be worth a place on a slip
            e = edge(prob, price) if priced else None
            from .markets import verdict as _verdict
            legs.append(Leg(
                div=f.div, league=state.league_name(f.div),
                date=f.date.isoformat(), time=f.time or "",
                home=f.home, away=f.away,
                group=grp, code=code,
                selection=row.get("sel") or code,
                label=row.get("label") or "",
                prob=float(prob), odds=float(ods), priced=priced,
                edge=e, verdict=_verdict(e) if priced else "",
            ))
    return legs


def _score(leg):
    """Rank legs. A priced leg is ranked by its edge - the only number that says
    anything about whether to take it. An unpriced leg has no edge to judge, so
    it falls back to how confident the model is, which is a weaker signal and
    is why such slips are labelled as having no bookmaker price."""
    if leg.edge is not None:
        return (1, leg.edge)
    return (0, leg.prob)


def build_slips(state, sizes=(5, 18, 30), div=None, groups=DEFAULT_GROUPS,
                min_odds=MIN_FAIR_ODDS):
    """Build one slip per requested size.

    Every slip is built from the same ranked pool, best first, taking at most one
    leg from each match. Returns only the sizes that could actually be filled,
    so a 30-leg slip is simply absent when there are not 30 matches to put in it
    - padding it with a second leg from a match already in the slip would be
    worse than not offering it.
    """
    legs = candidate_legs(state, div=div, groups=groups, min_odds=min_odds)
    if not legs:
        return []
    legs.sort(key=_score, reverse=True)

    # Best leg per match, so the pool cannot offer the same match twice.
    best_per_match = {}
    for l in legs:
        best_per_match.setdefault((l.div, l.home, l.away), l)
    pool = sorted(best_per_match.values(), key=_score, reverse=True)

    sizes = sorted({int(s) for s in sizes if s and int(s) > 0}, reverse=True)
    slips = []
    for size in sizes:
        if size > len(pool):
            continue
        slips.append(Slip(legs=list(pool[:size])))
    if len(slips) < 1:
        return []
    return slips


def format_odds(o):
    """Combined odds the way a slip is written: 6.50, 840.0, 1250000."""
    if o is None:
        return "-"
    if o < 10:
        return f"{o:.2f}"
    if o < 1000:
        return f"{o:.1f}"
    if o < 1e6:
        return f"{o:,.0f}"
    return f"{o:.3g}"


# ---------------------------------------------------------------------------
# Tips: slips built to a TARGET PRICE and a RANGE of leg counts
# ---------------------------------------------------------------------------
# build_slips() above builds by leg COUNT. What a slip is judged on is its total
# price, so the builder has to aim at the price - and at a length within a
# requested range, because "a 10-odds slip of 9 to 12 matches" and "a 10-odds
# slip of three matches" are different products even though the price is the
# same.
#
# WHY A RANGE, AND WHY IT IS NOT A SAFETY DEVICE
# The arithmetic is fixed. If n legs multiply to a price T, each leg is
# T ** (1/n) - so a 10 total over 9 legs is nine 1.29 picks, and over 12 legs it
# is twelve 1.26 picks. Every combination has the same joint probability, 1/T,
# because a leg's fair odds IS 1 divided by its probability. The 9-leg version is
# not likelier to land than the 3-leg one; it is the same 1-in-10 written with
# more rows.
#
# It becomes a real difference the moment real bookmaker prices are loaded,
# because each short-priced leg carries margin: thirty-four 1.20 legs multiply
# the book's edge 34 times, so the true chance of the whole thing falls well
# below 1 in 2000. The range is a shape the user asked for, not a way to make a
# 2000-odds slip more likely.
#
# MAX_OVERSHOOT is the furthest past its target a slip may land and still be
# called that slip. It is deliberately tight. At 1.6 a "20 odds" slip could be
# reported at 32.00, which is not a 20-odds slip to anyone reading it - the same
# failure as bolting an extra leg onto 19.98, just arrived at from the other
# side. The builder needs room to overshoot only while it is still part way
# through assembling the legs; _fill()'s repair pass is what brings the final
# number onto the target, and it needs a ceiling to work against, not slack.
MAX_OVERSHOOT = 1.15
MIN_LEGS = 2
MAX_LEGS = 60

# How close is close enough. Landing on 19.98 when the target is 20 IS a
# 20-odds slip. Without this the builder treated that as a miss and bolted on
# another leg, taking the target from 20 to 32.00, because the shortest usable
# leg is short and topping up 19.98 overshoots by a quarter of the whole slip.
TARGET_TOLERANCE = 0.02

# How far off the target a slip may be and still be preferred on leg count.
# A "10 odds" slip that pays 12.39 is a 12-odds slip to whoever reads it, so
# length is only allowed to win between lengths that all land near the price.
# Past this, the closest-to-target slip wins even if it is the shorter one.
CLOSE_ENOUGH = 1.05

# How far the repair pass will keep swapping to get closer to the target. A slip
# already inside the window is not "done" if a single swap would land it nearer
# the price: 12.39 is technically within a loose tolerance of 10, but a 10-odds
# slip that pays 12.39 is a 12-odds slip, and the number is what gets staked on.
REPAIR_STEPS = 12

# The slips the app offers, as target price -> acceptable leg counts.
#
#   10 odds    9-11 legs   each ~1.23-1.29
#   20 odds   14-17 legs   each ~1.19-1.24
#   100 odds  18-24 legs   each ~1.21-1.29
#
# Every window is bounded at BOTH ends, and that is the point. The old 2000-odds
# shape was (34, None) - no ceiling at all - so the builder reached the price by
# piling on matches rather than by choosing well: on a 65-fixture calendar it
# produced 46 legs, each near 1.18. A big-priced slip made of 46 nearly-certain
# legs is not the same product as one made of 30, and the longer one is the
# worse bet for the reason that matters: more legs means more independent
# chances to lose, and a leg at 1.18 has almost no upside to compensate.
#
# The 2000-odds slip is gone rather than merely re-shaped. At 2000 it needed 28
# or more matches, which only ever existed when the fixture list was padded out
# with a fortnight of fixtures - and a Champions League week has sixteen, so on
# the days this is actually wanted it could not be built at all. 100 sits where
# it can be reached honestly: eighteen legs at about 1.29, or twenty-four at
# about 1.21.
#
# The floor per leg is DERIVED, not fixed. A single hard floor of 1.25 quietly
# caps every slip: 1.25 ** 24 is 211, so a 100-odds slip could never exceed
# about 24 legs, and the 17-leg end of the 20-odds range would be unreachable.
# So the floor is worked out from the price and the length, and the ABSOLUTE
# floor below is the only real limit - past 1.15 a selection is nearly a
# certainty and adds risk without adding anything worth having.
ABSOLUTE_MIN_ODDS = 1.15


def leg_floor(target, max_legs):
    """The shortest acceptable leg for a slip of this price and length.

    Derived, not hard-coded, because a fixed floor caps the leg count (see
    ABSOLUTE_MIN_ODDS). Never below the absolute limit.
    """
    if max_legs <= 0:
        return MIN_FAIR_ODDS
    return max(ABSOLUTE_MIN_ODDS, target ** (1.0 / max_legs))


# Target price -> (min legs, max legs). max_legs None means "as many as the
# fixtures allow".
TIP_SHAPES = {
    10.0: (9, 11),
    20.0: (14, 17),
    100.0: (18, 24),
}
DEFAULT_TARGETS = (10.0, 20.0, 100.0)


def shape_for(target):
    """(min_legs, max_legs) for a target, falling back to a wide window."""
    t = float(target)
    for known, shape in TIP_SHAPES.items():
        if abs(known - t) < 1e-9:
            return shape
    # Unlisted target: allow anything the fixtures could sensibly supply.
    return (MIN_LEGS, None)


def _by_match(legs):
    """Legs grouped by the match they belong to, best price first in each group.

    Grouping rather than flattening is what makes the "one selection per match"
    rule cheap to enforce, and keeping every market of a match - not just the
    shortest - is what lets a slip swap a 1.20 for a 1.40 to reach its price.
    """
    out = {}
    for l in sorted(legs, key=_score, reverse=True):
        out.setdefault((l.div, l.home, l.away), []).append(l)
    return out


def _candidate_lengths(pool, target, min_n, max_n):
    """Slip lengths in the range worth ATTEMPTING, longest first.

    This is a cheap necessary condition, not a verdict. For a length n the
    useful price per leg is target ** (1/n), so a 10-odds slip over nine legs
    wants 1.29 each and a 2000-odds slip over 40 wants 1.21. A length is ruled
    out only when the fixtures cannot bracket the target at all - the cheapest
    n matches already overshoot it, or the dearest n still fall short.

    Earlier versions tried to decide achievability here by multiplying the n legs
    nearest the ideal price. That is a different question, and it failed both
    ways: a narrow per-leg band called a perfectly good 34-leg 2000-odds slip
    impossible, and a single product check missed lengths that other
    combinations reach easily. So this only rules out the hopeless and _fill()
    does the real work.
    """
    top = min(max_n or MAX_LEGS, MAX_LEGS)
    # The cheapest n-leg product is the shortest leg on each of n matches, and
    # the dearest is the longest - not whichever leg _score happens to rank
    # first, which is the strongest pick rather than the shortest price.
    short = sorted(min(l.odds for l in opts) for opts in pool.values())
    dear = sorted((max(l.odds for l in opts) for opts in pool.values()),
                  reverse=True)
    lo = target * (1.0 - TARGET_TOLERANCE)
    hi = target * MAX_OVERSHOOT
    out = []
    for n in range(min_n, top + 1):
        if n > len(short):
            break
        cheapest = 1.0
        for o in short[:n]:
            cheapest *= o
        dearest = 1.0
        for o in dear[:n]:
            dearest *= o
        if cheapest <= hi and dearest >= lo:
            out.append(n)
    # Longest first. build_tip() takes the first length that fills, so the order
    # decides how many matches the slip ends up with - returning these ascending
    # handed back the shortest every time, and the range was never used.
    return out[::-1]


def _fill(pool, target, n):
    """n legs, one per match, whose product lands as near `target` as the pool
    allows. Returns the legs, or None when this length cannot get there.

    Two stages. First a greedy pass: each leg is chosen as close as possible to
    the price the REMAINING legs must average, which steers the running product
    at the target instead of letting it drift past. The distance is a log ratio
    rather than a plain difference, because the targets span three orders of
    magnitude - 0.4 off 1.25 is a third of the leg and 0.4 off 2.0 is a fifth,
    and a flat difference would weigh those the same.

    Then a repair pass. Greedy is myopic about the last leg or two, so the
    product can finish a little off; swapping one leg at a time for another
    selection - a different market on a match already in the slip, or a leg on a
    match not yet used - pulls it back inside the window without disturbing the
    rest. This is what makes a 44-leg slip land on 2000 rather than on 1850.
    """
    lo = target * (1.0 - TARGET_TOLERANCE)
    hi = target * MAX_OVERSHOOT

    picked, per_league, used, product = [], {}, set(), 1.0
    for _ in range(n):
        left = n - len(picked)
        want = (target / product) ** (1.0 / left) if left else target
        best, best_cost = None, None
        for key, opts in pool.items():
            if key in used:
                continue
            for leg in opts:
                if product > 1.0 and product * leg.odds > hi:
                    continue               # this leg alone would overshoot
                # Spreading across competitions is a preference, not a veto. As a
                # hard filter it refused every league already used and settled
                # for a badly-priced leg from an untouched one, which put a
                # 20-odds target at 32. A penalty steers the same way without
                # blocking; it is light per repeat because a 44-leg slip passes
                # through most leagues many times over.
                seen = per_league.get(leg.div, 0)
                cost = abs(math.log(leg.odds / want)) * (1.0 + 0.01 * seen)
                if best_cost is None or cost < best_cost:
                    best, best_cost = leg, cost
        if best is None:
            return None
        picked.append(best)
        used.add((best.div, best.home, best.away))
        per_league[best.div] = per_league.get(best.div, 0) + 1
        product *= best.odds

    # Repair: swap single legs to bring the product onto the target. This runs
    # whether or not the product is already inside the window, and keeps going
    # while a swap genuinely improves it - stopping at the window edge is what
    # let a 10-odds target come out at 12.39. Bounded, so a fixture list that
    # cannot reach the target stops instead of churning.
    gap_now = abs(math.log(product / target))
    for _ in range(REPAIR_STEPS):
        swap, best_gap = None, gap_now
        for i, out_leg in enumerate(picked):
            rest = product / out_leg.odds
            out_key = (out_leg.div, out_leg.home, out_leg.away)
            for key, opts in pool.items():
                # A replacement may be another market on a match already in the
                # slip - still one selection per match - or a match not yet
                # used. Anything else would put two selections on one match.
                if key in used and key != out_key:
                    continue
                for leg in opts:
                    if leg is out_leg:
                        continue
                    new = rest * leg.odds
                    if new < lo or new > hi:
                        continue
                    gap = abs(math.log(new / target))
                    if gap < best_gap:
                        swap, best_gap = (i, leg), gap
        if swap is None:
            break
        i, leg = swap
        used.discard((picked[i].div, picked[i].home, picked[i].away))
        picked[i] = leg
        used.add((leg.div, leg.home, leg.away))
        product = 1.0
        for l in picked:
            product *= l.odds
        gap_now = best_gap

    return picked if lo <= product <= hi else None


def build_tip(state, target, div=None, groups=DEFAULT_GROUPS,
              min_odds=None, today=None, shape=None, horizon_days=None):
    """One slip: combined price `target`, length inside the requested range.

    `shape` is (min_legs, max_legs); it defaults to TIP_SHAPES for the target.
    Every length in the range the fixtures could reach is attempted, and the
    LONGEST one that also lands near the price is used - "10 odds" made of twelve
    matches rather than three is a different product from the same total, and
    the length range is what was asked for.

    The price still wins where it must. If no length in the range lands within
    CLOSE_ENOUGH of the target, the slip that lands nearest is returned rather
    than the longest, because a slip labelled 10 that pays 12.39 is a 12-odds
    slip to whoever reads it.

    Returns None when the fixtures cannot do it at all - too few upcoming matches
    for the range, or nothing priced well enough. That is the honest answer, and
    far better than padding a slip to look right.
    """
    if today is None:
        today = datetime.date.today()
    if shape is None:
        shape = shape_for(target)
    min_n, max_n = shape
    top = min(max_n or MAX_LEGS, MAX_LEGS)
    if min_n > MAX_LEGS or min_n < MIN_LEGS:
        # A single selection is not a slip, and more legs than the app will ever
        # build cannot be reached.
        return None
    # The per-leg floor comes from the price and the LONGEST length allowed, so
    # a 2000-odds slip may use short legs while a 10-odds one may not.
    floor = leg_floor(float(target), top)
    if min_odds is not None and min_odds > floor:
        floor = min_odds

    cutoff = today.isoformat()
    # Horizon. The lower bound is always today. The upper one is optional,
    # because a slip for "the next three days" and a slip for "everything
    # currently on the fixture list" are genuinely different products - the
    # first settles soon and the second drags in matches a week out that will
    # have moved on before half of it is played.
    if horizon_days and horizon_days > 0:
        end = (today + datetime.timedelta(days=int(horizon_days))).isoformat()
    else:
        end = "9999-12-31"
    legs = [l for l in candidate_legs(state, div=div, groups=groups,
                                      min_odds=floor)
            if cutoff <= l.date <= end]
    if not legs:
        return None
    pool = _by_match(legs)

    target = float(target)
    # Longest first, so among lengths that all land near the price the biggest
    # slip wins, and the "nearest" fallback below is only reached when none do.
    fills = []
    for n in _candidate_lengths(pool, target, min_n, top):
        picked = _fill(pool, target, n)
        if picked is None:
            continue
        product = 1.0
        for l in picked:
            product *= l.odds
        fills.append((abs(math.log(product / target)), n, picked))
        if product <= target * CLOSE_ENOUGH:
            break        # the longest good-enough slip has been found

    if not fills:
        # THE RANGE IS A PREFERENCE, NOT A PROMISE.
        #
        # Sometimes the competition asked for genuinely cannot supply the shape.
        # A Champions League round has sixteen matches and their shortest prices
        # sit around 1.27, so fourteen of them multiply to 34.40 - nowhere near
        # a 20-odds slip, which is why the shape asks for 14-17. But TWELVE of
        # them come to 19.95, which is the ticket. Refusing outright when the
        # person has specifically asked for that competition is less helpful
        # than giving them twelve legs that actually pay twenty.
        #
        # So: try shorter slips built from longer prices, and accept one ONLY if
        # it genuinely lands on the price. The "only if" is the whole safety
        # here - this is what the old ceiling-less 2000-odds shape abused to
        # pad its way to the target, and a slip that misses the number it is
        # labelled with is worse than no slip at all.
        for n in range(min_n - 1, MIN_LEGS - 1, -1):
            picked = _fill(pool, target, n)
            if picked is None:
                continue
            product = 1.0
            for l in picked:
                product *= l.odds
            miss = abs(math.log(product / target))
            if miss <= math.log(CLOSE_ENOUGH):
                fills.append((miss, n, picked))
                break

    if not fills:
        return None
    good = [f for f in fills if f[0] <= math.log(CLOSE_ENOUGH)]
    _, chosen_n, chosen = (good or fills)[0]
    relaxed = chosen_n < min_n
    slip = Slip(legs=list(chosen))
    slip.target = target
    slip.leg_range = (min_n, top)
    # Reported, not hidden. A slip built outside its range is still honest as
    # long as the reader can see that it is.
    slip.relaxed = relaxed
    slip.min_leg_odds = floor
    return slip


def build_tips(state, targets=DEFAULT_TARGETS, div=None,
               groups=DEFAULT_GROUPS, min_odds=None, today=None,
               horizon_days=None):
    """One slip per target price, in the order asked for.

    Each is built to its own price and its own length range rather than being
    grown from the previous one, so the 20-odds slip is not the 10-odds slip with
    extra legs.
    """
    out = []
    for t in targets:
        s = build_tip(state, t, div=div, groups=groups,
                  horizon_days=horizon_days,
                      min_odds=min_odds, today=today)
        if s is not None:
            out.append(s)
    return out


def format_probability(p):
    """A probability, or a '1 in N' when it is small enough that a percentage
    is just noise."""
    if p is None:
        return "-"
    if p >= 0.001:
        return f"{p * 100:.2f}%"
    inv = 1.0 / p if p > 0 else float("inf")
    if inv < 1e6:
        return f"1 in {inv:,.0f}"
    return f"1 in {inv:.2g}"
