"""Fetch club crests via API-Football (supersedes fetch_crests.py, whose
TheSportsDB free endpoint now returns 403 from many networks).

    python tools/fetch_crests_api.py

Needs LICER_API_FOOTBALL_KEY in .env or the environment (the same key the
installed app loads from ProgramData). ~11 requests: one team list per
league, then keyless logo downloads. Writes crests/<slug>.png + a
coverage_report.txt. Crests are club artwork (gitignored, personal use).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from licer.appstate import AppState          # noqa: E402
from licer.crest_fetch import fetch_all_crests  # noqa: E402
from licer.live import stored_key             # noqa: E402


def main():
    state = AppState()
    key = stored_key(state.settings)
    if not key:
        print("No API-Football key found. Set LICER_API_FOOTBALL_KEY in .env "
              "or in Settings -> Live Scores.")
        return 1
    got, already, missing = fetch_all_crests(state, key, progress=print)
    print(f"\nDone: {got} new, {already} already present, {len(missing)} missing.")
    for div, team, fn in missing:
        print(f"  missing {team} ({div}) -> save a badge as {fn}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
