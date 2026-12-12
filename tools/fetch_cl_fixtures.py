"""Champions League fixtures, from API-Football by date.

    python tools/fetch_cl_fixtures.py
    python tools/fetch_cl_fixtures.py --days 7

WHY THIS EXISTS
---------------
tools/fetch_fixtures.py gets its list from TheSportsDB, which covers the
Champions League poorly: on a real matchday it returned ONE fixture. So a
Champions League round - which is about eighteen matches - was simply not
available, and no amount of rebuilding the app could produce predictions for
games it had never heard of.

API-Football has the whole round, but only if you ask the right way. Three
things had to be got right:

  * BY DATE, not by league or season. /fixtures?league=2&next=20 is refused on
    the free plan ("no access to the Next parameter"), and adding a season is
    refused too (free plans see 2022-2024, not the current one). Plain
    /fixtures?date=YYYY-MM-DD needs neither and returns everything on that day.
  * BY COMPETITION NAME. The provider lists Sabah Baku v Slavia Prague TWICE on
    the same day - once as "UEFA Youth League" and once as "UEFA Champions
    League", same teams, same fixture data. Matching on team names alone would
    have pulled a handful of under-17 results into the senior competition, which
    is the exact mistake the live-results path was already fixed for.
  * DEDUPLICATED afterwards, because of that duplication.

COST
----
One request per day asked for. Seven days is 7 of your 100 a day.
"""
import argparse
import csv
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer import dataio, live
from licer.appstate import AppState
from licer.config import FIXTURES_FILE

# The senior competition. "Youth" is excluded deliberately and by name: the
# provider runs a parallel under-age Champions League with the same clubs.
WANTED = "champions league"
EXCLUDE = ("youth", "u19", "u17", "u18", "qualifying", "play-off",
           "playoff", "women")


def is_senior_cl(name):
    low = (name or "").lower()
    if WANTED not in low:
        return False
    return not any(x in low for x in EXCLUDE)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--days", type=int, default=7)
    args = ap.parse_args()

    state = AppState()
    key = live.stored_key(state.settings)
    if not key:
        print("No API-Football key set. Add one in Settings -> Live.")
        return 1

    path = os.path.join(state.data_dir, FIXTURES_FILE)
    rows = list(csv.DictReader(open(path, newline="", encoding="utf-8"))) \
        if os.path.exists(path) else []
    if rows:
        fieldnames = list(rows[0].keys())
    else:
        fieldnames = ["Div", "Date", "Time", "HomeTeam", "AwayTeam", "FTHG",
                      "FTAG", "FTR", "B365H", "B365D", "B365A",
                      "B365>2.5", "B365<2.5", "AvgH", "AvgD", "AvgA"]

    teams = state.teams("CL")
    today = datetime.date.today()
    found, skipped_youth, unmatched, seen = [], 0, [], set()

    for offset in range(max(1, args.days)):
        day = (today + datetime.timedelta(days=offset)).isoformat()
        try:
            raw = live.fetch_date(key, day)
        except live.LiveError as exc:
            print(f"  {day}: {exc}")
            continue
        for item in raw:
            fx = live.parse_fixture(item)
            if not fx or not is_senior_cl(fx.get("competition")):
                if fx and "youth" in (fx.get("competition") or "").lower():
                    skipped_youth += 1
                continue
            home = dataio.resolve_team(fx["home"] or "", teams, "CL")
            away = dataio.resolve_team(fx["away"] or "", teams, "CL")
            if not (home and away):
                unmatched.append(f"{fx['home']} v {fx['away']}")
                continue
            dedupe = (home, away)
            if dedupe in seen:
                continue
            seen.add(dedupe)
            found.append({
                "Div": "CL",
                "Date": day[8:10] + "/" + day[5:7] + "/" + day[:4],   # UK order
                "Time": (fx.get("date") or "")[11:16],
                "HomeTeam": home, "AwayTeam": away,
                "FTHG": "", "FTAG": "", "FTR": "",
                "B365H": "", "B365D": "", "B365A": "",
                "B365>2.5": "", "B365<2.5": "",
                "AvgH": "", "AvgD": "", "AvgA": "",
            })
        print(f"  {day}: {len(raw)} fixtures that day")

    if not found:
        print("\nNo Champions League fixtures found. Check Settings -> Live has a key.")
        return 1

    # Replace the existing CL rows, keep every other league exactly as it was.
    kept = [r for r in rows if r.get("Div") != "CL"]
    combined = kept + [{k: r.get(k, "") for k in fieldnames} for r in found]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(combined)

    print(f"\nAdded {len(found)} Champions League fixtures; "
          f"{len(kept)} other fixtures kept.")
    if skipped_youth:
        print(f"  ignored {skipped_youth} youth-league entries the provider also "
              f"lists, same clubs")
    if unmatched:
        print(f"  {len(unmatched)} could not be matched to your CL team list:")
        for u in unmatched[:8]:
            print("     ", u)
    print("\nBy round:")
    for r in sorted(found, key=lambda x: (x["Date"], x["HomeTeam"])):
        print(f"   {r['Date']}  {r['Time']}  {r['HomeTeam']:<18} v {r['AwayTeam']}")
    print("\nReload the app (Settings -> Reload data) and the Predictions page "
          "will now take CL selections.")
    return 0


if __name__ == "__main__":
    sys.exit(main())