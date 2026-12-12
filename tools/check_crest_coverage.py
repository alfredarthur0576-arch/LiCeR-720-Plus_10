"""
Check, WITHOUT needing internet, which teams already have a local crest file and
which ones will need  tools/fetch_crests.py  (or a manually saved PNG).

    python tools/check_crest_coverage.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer.appstate import AppState  # noqa: E402
from licer.config import CRESTS_DIR  # noqa: E402
from tools.fetch_crests import ALIAS, slug  # noqa: E402

EXT = (".png", ".jpg", ".jpeg", ".webp")


def has_file(team):
    base = slug(team)
    return any(os.path.exists(os.path.join(CRESTS_DIR, base + e)) for e in EXT)


def main():
    state = AppState()
    leagues = state.leagues()
    if not leagues:
        print("No league data loaded - put the CSV files in the data folder first.")
        return
    total = have = 0
    missing = []
    for div in leagues:
        teams = state.teams(div)
        div_have = sum(1 for t in teams if has_file(t))
        print(f"{state.league_name(div):28} {div_have:3}/{len(teams):<3} teams already have a crest file")
        total += len(teams)
        have += div_have
        for t in teams:
            if not has_file(t):
                missing.append((div, t))

    print(f"\n{have}/{total} teams already have a local crest picture.")
    if missing:
        print(f"{len(missing)} still need one. Of those, this script recognises a name for:")
        known = [m for m in missing if m[1] in ALIAS]
        unknown = [m for m in missing if m[1] not in ALIAS]
        print(f"  {len(known)} have a full-name alias on file (e.g. 'Man City' -> 'Manchester City')")
        print(f"  {len(unknown)} have no alias - fetch_crests.py just tries the name as it is. That is "
             "fine for well-known clubs (e.g. Arsenal, Barcelona, Juventus) but a few smaller or "
             "differently-spelled clubs in this list may still come back empty and need a manual PNG.")
        if unknown:
            print("\nNo alias on file for (fetch_crests.py will try the plain name as-is):")
            for div, t in unknown:
                print(f"   [{div}] {t}  ->  {slug(t)}.png")
        print("\nRun  python tools/fetch_crests.py  (with internet) to fetch what it can, then "
             "re-run this check. Anything still missing after that: save a PNG yourself into "
             "the crests folder using the file name shown.")
    else:
        print("Every team in every loaded league already has a local crest file.")


if __name__ == "__main__":
    main()
