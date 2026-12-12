"""Remember the slips the app handed out, and settle them once results arrive.

WHY THIS EXISTS
The Daily Tips panel rebuilds every few minutes and usually produces a
different set of matches each time. That is right for a live panel and fatal for
grading: by the time a match is played there is no record of what the slip
actually said, so nothing can be ticked or crossed. This module is the memory -
each distinct set of legs is written down once, and scored against the results
whenever those results turn up.

WHAT "WON" MEANS
An accumulator pays only if EVERY leg wins. One wrong leg loses the whole slip,
which is the entire risk and the reason a 2000-odds slip is not simply nine
100-odds slips. So there is no partial credit here, and the leg count is
reported precisely because it decides how brutal that is.

THE HONEST PART: PENDING IS THE NORMAL STATE
A slip is built from matches that have not happened yet. The app cannot know
whether it won until those results exist on disk, which means until the
football-data.co.uk files for that matchday have been downloaded and loaded.
Until then a slip reads "waiting for results", not "won" and not "lost". It will
not guess, and it will not show a result for a match it has no score for.

A slip whose results never arrive stays pending forever. That is correct: it
means the result was never loaded, not that the slip was void.
"""
import datetime
import hashlib
import io
import json
import os
from typing import Any, Dict, List, Optional

from .dataio import resolve_team
from .markets import evaluate

# Where the remembered slips live. Inside the data folder so it is next to
# everything else the app writes, and so a shared copy of the folder carries it.
HISTORY_FILE = "slip_history.json"

MAX_KEPT = 60


def _path(data_dir: str) -> str:
    return os.path.join(data_dir, HISTORY_FILE)


def signature(slip) -> str:
    """A stable id for "the same set of picks".

    Built from the legs, in a fixed order, so a rebuild that happens to choose
    the same matches is recognised as the same slip rather than logged twice.
    The probabilities are deliberately excluded: they drift on every rebuild even
    when the picks do not, which would make every rebuild look new.

    The DATE IS PART OF IT. Two fixtures between the same two clubs on different
    days are different bets, and treating them as one meant a second slip got
    silently folded into the first and the tally counted it once. Caught by
    tests/test_slipbook.py, not by reading the code.
    """
    parts = sorted(f"{l.div}|{l.date}|{l.home}|{l.away}|{l.code}|{l.selection}"
                   for l in slip.legs)
    h = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()
    return h[:16]


def _leg_row(leg) -> Dict[str, Any]:
    return {
        "div": leg.div,
        "league": leg.league,
        "date": leg.date,
        "home": leg.home,
        "away": leg.away,
        "group": leg.group,
        "code": leg.code,
        "selection": leg.selection,
        "label": leg.label,
        "odds": round(leg.odds, 3),
        "prob": round(leg.prob, 4),
    }


class SlipHistory:
    """Remembers slips and settles them. Loads lazily and saves on change."""

    def __init__(self, data_dir: str):
        self.path = _path(data_dir)
        self.entries: List[Dict[str, Any]] = []
        self._load()

    def _load(self) -> None:
        try:
            with io.open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("slips"), list):
                self.entries = data["slips"]
        except (OSError, ValueError):
            self.entries = []

    def save(self) -> None:
        try:
            tmp = self.path + ".tmp"
            with io.open(tmp, "w", encoding="utf-8") as f:
                json.dump({"slips": self.entries}, f, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass        # a read-only folder must not break the tips panel

    # -- recording -------------------------------------------------------
    def record(self, slip, when: Optional[datetime.date] = None) -> Optional[Dict]:
        """Remember a slip if it is new. Returns the entry either way."""
        if slip is None or not slip.legs:
            return None
        sig = signature(slip)
        for e in self.entries:
            if e["sig"] == sig:
                return e       # already known; its settlement is up to date

        when = when or datetime.date.today()
        entry = {
            "sig": sig,
            "built": when.isoformat(),
            "target": slip.target,
            "legs": len(slip.legs),
            "combined": round(slip.combined_odds, 2),
            "modelProb": (round(slip.model_prob, 6)
                          if slip.model_prob else None),
            "legRange": list(slip.leg_range) if slip.leg_range else None,
            "picks": [_leg_row(l) for l in slip.legs],
            # Settlement fields, filled in by settle().
            "status": "pending",
            "won": 0,
            "lost": 0,
            "unsettled": len(slip.legs),
            "settledOn": None,
        }
        self.entries.append(entry)
        # Newest last, trimmed oldest first, so the list stays usable.
        if len(self.entries) > MAX_KEPT:
            self.entries = self.entries[-MAX_KEPT:]
        self.save()
        return entry

    # -- settling --------------------------------------------------------
    def settle(self, by_div) -> int:
        """Score every remembered slip against whatever results now exist.

        Safe to call as often as you like: it only writes when something
        actually changed, so a pending slip does not rewrite the file on every
        refresh.
        """
        index = _result_index(by_div)
        changed = 0
        for e in self.entries:
            if e.get("status") == "won" or e.get("status") == "lost":
                continue
            won = lost = waiting = 0
            for p in e["picks"]:
                m = _find(index, p)
                if m is None:
                    waiting += 1
                    p["status"] = "pending"
                    continue
                out = evaluate(p["code"], p["selection"], m)
                if out is None:
                    # The match is there but the columns for this market are
                    # not. Counted as waiting rather than lost: the model made
                    # the pick, the data cannot answer it.
                    waiting += 1
                    p["status"] = "pending"
                elif out == "Won":
                    won += 1
                    p["status"] = "won"
                else:
                    lost += 1
                    p["status"] = "lost"
                # The score that settled it, so the page can show WHY a leg is
                # red without the reader having to go and look it up. Only
                # written when the match actually has a result.
                if getattr(m, "played", False):
                    p["score"] = "%s-%s" % (m.fthg, m.ftag)
            new = {"won": won, "lost": lost, "unsettled": waiting}
            # A slip is decided only once every leg has an answer. Until the
            # last match lands there is no verdict, because one unresolved leg
            # could still turn the whole slip.
            if waiting == 0:
                new["status"] = "won" if lost == 0 and won > 0 else "lost"
                new["settledOn"] = datetime.date.today().isoformat()
            else:
                new["status"] = "pending"
            if any(e.get(k) != v for k, v in new.items()):
                e.update(new)
                changed += 1
        if changed:
            self.save()
        return changed

    # -- reading ---------------------------------------------------------
    def for_display(self, limit: int = 40) -> List[Dict[str, Any]]:
        """Settled slips first, then the ones still waiting.

        Within the waiting ones, a slip that has ALREADY lost a leg comes before
        one that is still alive. It is not settled - other matches are still to
        come - but it is decided news, and burying it under live slips hid the
        one fact the person most wants to know.
        """
        done = [e for e in self.entries if e.get("status") in ("won", "lost")]
        waiting = [e for e in self.entries if e.get("status") == "pending"]
        done.sort(key=lambda e: (e.get("settledOn") or "", e.get("built") or ""),
                  reverse=True)
        waiting.sort(key=lambda e: (int(e.get("lost") or 0) > 0,
                                    e.get("built") or ""), reverse=True)
        return (done + waiting)[:limit]

    def summary(self) -> Dict[str, Any]:
        won = [e for e in self.entries if e.get("status") == "won"]
        lost = [e for e in self.entries if e.get("status") == "lost"]
        pending = [e for e in self.entries if e.get("status") == "pending"]
        return {
            "total": len(self.entries),
            "won": len(won),
            "lost": len(lost),
            "pending": len(pending),
            # Stated plainly rather than dressed up: these are the arithmetic
            # odds the model itself produced for these slips.
            "note": (
                "An accumulator pays only if every leg wins. These are the "
                "model's own figures for the slips it built, so a 10-odds slip "
                "is roughly a 1-in-10 shot and a 2000-odds slip roughly 1 in "
                "2,000. Losses here are expected, not a fault."
            ),
        }


def _result_index(by_div) -> Dict[str, List[Any]]:
    """Every played match, by division, newest first."""
    out: Dict[str, List[Any]] = {}
    for div, ms in (by_div or {}).items():
        out[div] = [m for m in ms if m.played]
    return out


def _find(index: Dict[str, List[Any]], pick: Dict[str, Any]):
    """The played match behind a recorded pick, or None.

    Matched on date first, which is exact. The team names come from TheSportsDB
    while the results come from football-data.co.uk, so they agree on every team
    currently in the data but the fuzzy fallback is here because a future file
    may spell one differently - and a wrong match would silently mark a leg lost.
    """
    ms = index.get(pick.get("div")) or []
    want = pick.get("date")
    same_day = [m for m in ms if str(m.date) == str(want)]
    if len(same_day) == 1:
        return same_day[0]
    if not same_day:
        return None
    # More than one fixture on the day: fall back to names rather than guessing.
    names = {m.home.lower() for m in same_day} | {m.away.lower() for m in same_day}
    for t in (pick.get("home"), pick.get("away")):
        r = resolve_team(t or "", names)
        if r:
            for m in same_day:
                if m.home.lower() == r or m.away.lower() == r:
                    return m
    return None
