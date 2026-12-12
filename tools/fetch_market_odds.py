"""Fetch real bookmaker prices for upcoming fixtures.

    python tools/fetch_market_odds.py
    python tools/fetch_market_odds.py --markets h2h
    python tools/fetch_market_odds.py --check

Needs a free key from https://the-odds-api.com (no card). Put it in Settings ->
Market odds, or in the LICER_ODDS_API_KEY environment variable.

COST, because this is the part that is easy to get wrong. The Odds API charges
one credit per market per region, per call, so:

    14 leagues x 1 market  x 1 region = 14 credits   (h2h only)
    14 leagues x 2 markets x 1 region = 28 credits   (h2h + totals)

The free tier allows 500 credits a MONTH. So the default here is h2h only,
which is a daily refresh for a month with room to spare. Asking for totals as
well doubles it and will run out around the 18th; --markets h2h,totals is
there if you want it, but it is a monthly decision, not a daily habit.

WHAT IT WRITES
Prices go into AvgCH/AvgCD/AvgCA/AvgC>2.5/AvgC<2.5 columns in
_upcoming_fixtures.csv. Those are the columns the loader already reads into
Match.mkt, and a slip leg with a price there is already marked "priced", so no
other part of the app needs to know this script exists.
"""
import argparse
import csv
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer import dataio, oddsfeed
from licer.appstate import AppState
from licer.config import FIXTURES_FILE

# The columns _odds_block reads, and which key in the parsed block each holds.
COLUMNS = (("1", "AvgCH"), ("X", "AvgCD"), ("2", "AvgCA"),
           ("O2.5", "AvgC>2.5"), ("U2.5", "AvgC<2.5"))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--markets", default="h2h",
                    help="comma separated; h2h is 1 credit per league, "
                         "adding totals doubles it")
    ap.add_argument("--region", default="uk")
    ap.add_argument("--check", action="store_true",
                    help="report which leagues the provider lists and exit "
                         "without spending any credit")
    args = ap.parse_args()

    state = AppState()
    key = oddsfeed.stored_key(state.settings)
    if not key:
        print("No Odds API key set.")
        print("Get a free one at https://the-odds-api.com (no card), then put")
        print("it in Settings -> Market odds, or set LICER_ODDS_API_KEY.")
        return 1

    if args.check:
        sports = oddsfeed.available_sports(key)      # free, costs nothing
        print(f"The provider lists {len(sports)} sports.\n")
        ok = bad = 0
        for div, sport in sorted(oddsfeed.SPORT_KEYS.items()):
            if sport in sports:
                ok += 1
                print(f"  ok    {div:<4} {sport}")
            else:
                bad += 1
                print(f"  MISS  {div:<4} {sport}")
        print(f"\n{ok} of your divisions are available, {bad} are not.")
        print("Check the /sports listing for any marked MISS - a typo here means")
        print("that league silently keeps fair prices instead of real ones.")
        return 0

    markets = args.markets
    cost = len(oddsfeed.SPORT_KEYS) * len(markets.split(",")) * 1
    print(f"Fetching {markets} for {len(oddsfeed.SPORT_KEYS)} leagues.")
    print(f"This costs about {cost} credits of your 500 a month.\n")

    prices, used, unknown = oddsfeed.fetch_markets(
        key, region=args.region, markets=markets)
    if unknown:
        print(f"  (the provider does not list: {', '.join(unknown)})")

    # Write into the fixture file, keeping every existing column.
    path = os.path.join(state.data_dir, FIXTURES_FILE)
    if not os.path.exists(path):
        print(f"No {FIXTURES_FILE} in the data folder. Run fetch_fixtures.py first.")
        return 1
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        print("That fixture file is empty.")
        return 1

    fieldnames = list(rows[0].keys())
    for _, col in COLUMNS:
        if col not in fieldnames:
            fieldnames.append(col)

    hit = miss = 0
    unmatched = []
    for row in rows:
        div = row.get("Div", "")
        key_ = (div, dataio._fold(row.get("HomeTeam", "")),
                dataio._fold(row.get("AwayTeam", "")))
        p = prices.get(key_)
        if not p:
            miss += 1
            unmatched.append(f"{div} {row.get('HomeTeam')} v {row.get('AwayTeam')}")
            for _, col in COLUMNS:
                row[col] = ""
            continue
        hit += 1
        for mkt, col in COLUMNS:
            row[col] = p.get(mkt, "")

    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

    oddsfeed.save_cache(state.data_dir, {
        "fetched": used,
        "markets": markets,
        "priced": hit,
        "unpriced": miss,
    })

    print(f"Priced {hit} of {len(rows)} upcoming fixtures.  Credits used: {used}")
    if unmatched:
        print(f"\nNo price for {len(unmatched)} - either not listed yet or the")
        print("provider spells a club differently. These keep fair odds:")
        for u in unmatched[:12]:
            print("   ", u)
    print("\nPrices are in the fixture file now. Reload the app to use them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())