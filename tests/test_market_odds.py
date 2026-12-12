"""Bookmaker prices from The Odds API.

    python tests/test_market_odds.py

THE BUG THIS FILE EXISTS FOR
---------------------------
The first version of _num() decided a price was American odds if it fell
between -100 and 100. Every ordinary decimal price is in that range, so
Arsenal's 1.85 was "converted" to 1 + 100/1.85 = 55.05. Nothing crashed. No
error was raised. The file filled up with plausible-looking nonsense.

The rule that is actually right: American odds are the only NEGATIVE prices
there are, and decimal odds are always above 1. So the sign alone decides.

That is worth pinning hard, because the failure mode is silent - a slip would
quote 55.05 for Arsenal to win and still look like a working price column.

The other thing pinned here is that the 2.5 totals line is the only one used.
The provider also quotes 1.5, 3.5 and more; substituting one of those for the
2.5 line would price a market nobody quoted.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer.oddsfeed import _num, parse_event

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


# The shape The Odds API actually returns: several bookmakers, each with an
# h2h market and a totals market, plus a spread the app has no column for.
EVENT = {
    "home_team": "Arsenal",
    "away_team": "Leeds",
    "bookmakers": [
        {"markets": [{"key": "h2h", "outcomes": [
            {"name": "Arsenal", "price": 1.85},
            {"name": "Draw", "price": 4.20},
            {"name": "Leeds", "price": 4.50}]}]},
        {"markets": [{"key": "h2h", "outcomes": [
            {"name": "Arsenal", "price": 1.90},
            {"name": "Draw", "price": 4.10},
            {"name": "Leeds", "price": 4.40}]}]},
        {"markets": [{"key": "totals", "outcomes": [
            {"name": "Over", "price": 1.80, "point": 2.5},
            {"name": "Under", "price": 2.05, "point": 2.5}]}]},
        {"markets": [{"key": "spreads", "outcomes": [
            {"name": "Arsenal", "price": 1.95, "point": -0.5}]}]},
        {"markets": [{"key": "totals", "outcomes": [
            {"name": "Over", "price": 1.40, "point": 3.5},
            {"name": "Under", "price": 2.90, "point": 3.5}]}]},
    ],
}

print("\n== decimal prices are left alone ==")
check("1.85 stays 1.85", abs(_num("1.85") - 1.85) < 1e-9, _num("1.85"))
check("2.05 stays 2.05", abs(_num("2.05") - 2.05) < 1e-9, _num("2.05"))
check("a number stays a number", abs(_num(1.5) - 1.5) < 1e-9, _num(1.5))
check("and it is never turned into something above 50",
      _num("1.85") < 2.5, _num("1.85"))

print("\n== American odds convert ==")
check("-150 becomes 1.667", abs(_num("-150") - 1.6667) < 0.001, _num("-150"))
check("-110 becomes 1.909", abs(_num(-110) - 1.909) < 0.001, _num(-110))

print("\n== nonsense is refused rather than guessed ==")
for bad in ("not a price", None, "", "abc", 0, "0", 1.0):
    check(f"{bad!r} gives None", _num(bad) is None, _num(bad))

print("\n== the event parses to the prices the loader expects ==")
p = parse_event(EVENT)
check("home is the average across bookmakers, not the first one",
      abs(p.get("1", 0) - 1.875) < 0.001, p.get("1"))
check("draw likewise", abs(p.get("X", 0) - 4.15) < 0.001, p.get("X"))
check("away likewise", abs(p.get("2", 0) - 4.45) < 0.001, p.get("2"))
check("over 2.5 is the 2.5 line only",
      abs(p.get("O2.5", 0) - 1.80) < 0.001, p.get("O2.5"))
check("under 2.5 likewise", abs(p.get("U2.5", 0) - 2.05) < 0.001, p.get("U2.5"))
check("the 3.5 line is ignored, not substituted for 2.5",
      p.get("O2.5") != 1.40, p.get("O2.5"))
check("spreads are ignored - there is no column for them",
      "spreads" not in p and all(k in {"1", "X", "2", "O2.5", "U2.5"} for k in p),
      sorted(p))
check("the keys match what _odds_block reads",
      set(p) <= {"1", "X", "2", "O2.5", "U2.5"}, sorted(p))
check("every price is above 1.0",
      all(v > 1.0 for v in p.values()), p)

print("\n== degenerate payloads do not crash ==")
check("no bookmakers gives nothing", parse_event({"home_team": "A",
      "away_team": "B", "bookmakers": []}) == {})
check("a null event gives nothing", parse_event({}) == {})
check("an outcome with no price is skipped", "1" not in parse_event(
    {"home_team": "A", "away_team": "B", "bookmakers": [
        {"markets": [{"key": "h2h", "outcomes": [
            {"name": "A", "price": None},
            {"name": "B", "price": "oops"}]}]}]}))

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: {FAILED}")
    sys.exit(1)
print("ALL PASS")