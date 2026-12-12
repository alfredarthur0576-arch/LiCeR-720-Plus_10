"""Check the live statistics path against the REAL provider, not a stub.

Run once, costs one API request:

    python tests/check_live_stats_real.py

Every other statistics test in this repo feeds it invented payloads. That is
the right way to pin behaviour, but it cannot answer the only question that
matters the first time a real match is in play: does the provider actually send
the fields the page draws, under the labels it claims?

The things worth seeing:
  * the real shape of /fixtures/statistics
  * which labels it really uses - "Shots on Goal" vs "Shots on Target",
    "Total Shots" vs "Shots Total", "Yellow" vs "Yellow Cards"
  * that the rows the page draws are the rows that came back
  * that offsides really are reported, which is the only reason they appear
    anywhere in this app
  * that a figure the provider did not send stays None and is never drawn as 0

Prints a report. Does not modify anything.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer.live import (find_stat, fetch_live, fetch_statistics, parse_fixture,
                        parse_statistics, stored_key)
from licer.appstate import AppState
from server.app import _live_stat_rows

state = AppState()
key = stored_key(state.settings)

if not key:
    print("No API key set, so there is nothing to check against.")
    print("Add one in Settings -> Live and run this again.")
    sys.exit(1)

raw = fetch_live(key)
fixtures = [f for f in (parse_fixture(i) for i in raw) if f and f.get("id")]

print(f"Live fixtures worldwide: {len(fixtures)}")
if not fixtures:
    print()
    print("Nothing is live anywhere right now, so there is no fixture to pull")
    print("statistics for. Run this during a match - Brazilian, Argentine and")
    print("Ecuadorian games often run past midnight UK time, so there is usually")
    print("something on even when the European leagues are finished.")
    sys.exit(0)

# Try a few fixtures and use the first that actually reports anything.
#
# Statistics coverage is per-competition, not universal: an Argentine Primera or
# an Ecuadorian Liga Pro game reports the full set, while a Brazilian third-tier
# or Honduran Liga Nacional game returns an empty list for the same endpoint on
# the same key. That is the provider's coverage, not a fault here - so the
# checker must not conclude "broken" from the first fixture it tries.
fixtures.sort(key=lambda f: -(f.get("minute") or 0))

chosen = None
tried = []
for fx in fixtures[:6]:
    stats = fetch_statistics(key, fx["id"])
    by = parse_statistics(stats)
    tried.append((fx, len(by)))
    if by:
        chosen = (fx, stats, by)
        break

print()
print("Coverage probe (statistics are per-competition, not universal):")
for fx, blocks in tried:
    mark = "reports" if blocks else "empty"
    print(f"  {mark:<8} {fx['home'][:22]:<22} v {fx['away'][:22]:<22} "
          f"{str(fx.get('competition'))[:22]}")

if not chosen:
    print()
    print("None of the fixtures in play report statistics.")
    print("That is normal for minor divisions at this hour. Re-run during a")
    print("matchday in a major league - the big five almost always carry it.")
    sys.exit(0)

fx, stats, by_team = chosen
minute = fx.get("minute")
clock = "HT" if fx.get("status") == "HT" else (f"{minute}'" if minute else fx.get("status"))
print()
print(f"Fixture chosen: {fx['home']} v {fx['away']}")
print(f"                {fx.get('competition')}  |  id={fx['id']}  |  {clock}")

print()
print(f"Teams reported: {len(by_team)}")
for team, values in by_team.items():
    print(f"  {team}")
    for label in sorted(values):
        print(f"      {label:<26} {values[label]}")

rows = _live_stat_rows(by_team, fx)
print()
print(f"Rows the page would draw: {len(rows)}")
for row in rows:
    print(f"      {row['label']:<14} {str(row['home']):>5}  {str(row['away']):>5}"
          f"   ({row['key']})")

print()
print("What this tells us:")
missing = [w for w in ("shots", "onTarget", "corners", "yellow", "possession")
           if w not in {r["key"] for r in rows}]
print(f"  fields the page wants        : {len(rows)} of 10 arrived")
print(f"  absent from this fixture     : {missing or 'none'}")
print(f"  offsides reported            : "
      f"{'yes' if any(r['key'] == 'offsides' for r in rows) else 'no'}")
none_rows = [r["label"] for r in rows if r["home"] is None or r["away"] is None]
print(f"  rows with an unreported side : {none_rows or 'none'}")
print()
print("  A missing field above is normal for some fixtures and does not mean the")
print("  page is broken - the row is left out rather than drawn as a zero.")
print("  If shots, on-target and corners are missing TOGETHER for a major")
print("  league, that would be worth investigating.")