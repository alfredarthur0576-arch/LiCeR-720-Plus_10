"""Backfill results for ESPN-only competitions (v1.2).

football-data.co.uk publishes no files for the UEFA Europa/Conference
Leagues or the domestic cups, so their played-match history is built here
from ESPN's public scoreboard (one request per day, dates=YYYYMMDD),
scanning the weekdays those competitions actually play on:

  UEL/UECL   Wed+Thu, Aug-May        (league phase Thu, knockouts Wed/Thu)
  LC/FAC/CR/CI/DFB/CF  Tue-Thu (+Sat/Sun for FAC/CF rounds), cup windows

Output: data/<CODE>_<season>.csv in the usual layout (Div,Date,Time,
HomeTeam,AwayTeam,FTHG,FTAG,FTR). Team names are ESPN display names -
consistent within each competition, which is all the loader/model needs.
Completed matches only (status completed + numeric scores).

    python tools/fetch_espn_competitions.py [--only UEL,LC] [--seasons 2024,2025,2026]

Run it before a release; the CSVs ship in the installer seed (data/*
onlyifdoesntexist) and the app's own refresh then only needs fixtures
(ESPN upcoming scoreboard) for these divisions.
"""
import argparse
import csv
import datetime
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from licer.config import DATA_DIR  # noqa: E402

UA = {"User-Agent": "LiCeR-720+ backfill (personal analysis tool)"}
BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={day}"

# code -> (espn slug, scan weekdays Mon=0..Sun=6, window (start_md, end_md))
COMPS = {
    "UEL": ("uefa.europa", (2, 3), ((8, 1), (5, 31))),
    "UECL": ("uefa.europa.conf", (2, 3), ((7, 1), (5, 31))),
    "LC": ("eng.league_cup", (1, 2, 3), ((8, 1), (3, 31))),
    "FAC": ("eng.fa", (1, 2, 3, 5, 6), ((11, 1), (5, 31))),
    "CR": ("esp.copa_del_rey", (1, 2, 3), ((10, 1), (4, 30))),
    "CI": ("ita.coppa_italia", (1, 2, 3), ((8, 1), (5, 31))),
    "DFB": ("ger.dfb_pokal", (1, 2, 3), ((8, 1), (5, 31))),
    "CF": ("fra.coupe_de_france", (1, 2, 3, 5, 6), ((12, 1), (5, 31))),
}

FIELDS = ["Div", "Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "FTR"]


def _get_day(slug, day):
    url = BASE.format(slug=slug, day=day.strftime("%Y%m%d"))
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _rows_for_day(code, slug, day):
    try:
        data = _get_day(slug, day)
    except Exception:
        return []
    out = []
    for ev in data.get("events") or []:
        comp = (ev.get("competitions") or [{}])[0]
        st = ((comp.get("status") or {}).get("type") or {})
        if not (st.get("completed") or str(st.get("state")) == "post"):
            continue
        sides = {}
        for c in comp.get("competitors") or []:
            score = c.get("score")
            # ESPN returns score as a string number (or dict with $ref in newer shape)
            if isinstance(score, dict):
                score = score.get("value")
            sides[c.get("homeAway")] = (((c.get("team") or {}).get("displayName") or "").strip(), score)
        home, hs = sides.get("home", ("", None))
        away, as_ = sides.get("away", ("", None))
        if not home or not away or hs is None or as_ is None:
            continue
        try:
            hg, ag = int(float(hs)), int(float(as_))
        except (TypeError, ValueError):
            continue
        res = "H" if hg > ag else ("A" if ag > hg else "D")
        when = ev.get("date") or comp.get("date") or ""
        tm = ""
        try:
            tm = datetime.datetime.fromisoformat(when.replace("Z", "+00:00")).strftime("%H:%M")
        except ValueError:
            pass
        out.append([code, day.strftime("%d/%m/%Y"), tm, home, away, hg, ag, res])
    return out


def _season_window(year, window):
    (sm, sd), (em, ed) = window
    start = datetime.date(year, sm, sd) if sm >= 7 else datetime.date(year - 1, sm, sd)
    # seasons starting Aug Y run to May Y+1; windows given in start-year terms
    if sm >= 7:
        start = datetime.date(year, sm, sd)
        end = datetime.date(year + 1, em, ed)
    else:
        start = datetime.date(year, sm, sd)
        end = datetime.date(year + 1, em, ed) if em < sm else datetime.date(year, em, ed)
    return start, end


def backfill(code, season_year, delay=0.25):
    slug, weekdays, window = COMPS[code]
    start, end = _season_window(season_year, window)
    rows, seen = [], set()
    day = start
    while day <= end:
        if day.weekday() in weekdays:
            for r in _rows_for_day(code, slug, day):
                key = (r[1], r[3], r[4])
                if key not in seen:
                    seen.add(key)
                    rows.append(r)
            time.sleep(delay)
        day += datetime.timedelta(days=1)
    rows.sort(key=lambda r: (datetime.datetime.strptime(r[1], "%d/%m/%Y"), r[3]))
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", default="", help="comma-separated codes (default: all)")
    ap.add_argument("--seasons", default="2023,2024,2025,2026",
                    help="season start years (default 2023-2026; 2026 = current, partial)")
    args = ap.parse_args()
    codes = [c.strip() for c in args.only.split(",") if c.strip()] or list(COMPS)
    seasons = [int(s) for s in args.seasons.split(",") if s.strip()]
    today = datetime.date.today()
    for code in codes:
        for year in seasons:
            rows = backfill(code, year)
            # never write future-dated rows from a partial season scan
            rows = [r for r in rows
                    if datetime.datetime.strptime(r[1], "%d/%m/%Y").date() <= today]
            if not rows:
                print(f"{code} {year}-{year+1}: no completed matches found", flush=True)
                continue
            path = os.path.join(DATA_DIR, f"{code}_{year}-{str(year+1)[2:]}.csv")
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(FIELDS)
                w.writerows(rows)
            print(f"{code} {year}-{year+1}: {len(rows)} matches -> {os.path.basename(path)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
