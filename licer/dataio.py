"""Reads football-data.co.uk CSV files (results, stats and odds)."""
import csv
import difflib
import glob
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional

from .config import LEAGUES, LIVE_RESULTS_FILE


def _int(v):
    try:
        if v is None or str(v).strip() == "":
            return None
        return int(float(v))
    except (ValueError, TypeError):
        return None


def _float(v):
    try:
        if v is None or str(v).strip() == "":
            return None
        return float(v)
    except (ValueError, TypeError):
        return None


def parse_date(s):
    s = (s or "").strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def season_of(d: date) -> str:
    y = d.year if d.month >= 7 else d.year - 1
    return f"{y}/{str(y + 1)[2:]}"


@dataclass
class Match:
    div: str
    date: date
    time: str
    home: str
    away: str
    fthg: Optional[int] = None
    ftag: Optional[int] = None
    hthg: Optional[int] = None
    htag: Optional[int] = None
    hs: Optional[int] = None
    as_: Optional[int] = None
    hst: Optional[int] = None
    ast: Optional[int] = None
    hf: Optional[int] = None
    af: Optional[int] = None
    hc: Optional[int] = None
    ac: Optional[int] = None
    hy: Optional[int] = None
    ay: Optional[int] = None
    hr: Optional[int] = None
    ar: Optional[int] = None
    hxg: Optional[float] = None
    axg: Optional[float] = None
    mkt: Dict[str, float] = field(default_factory=dict)    # market-average odds
    b365: Dict[str, float] = field(default_factory=dict)   # Bet365 odds

    @property
    def played(self):
        return self.fthg is not None and self.ftag is not None

    @property
    def season(self):
        return season_of(self.date)

    @property
    def result(self):
        if not self.played:
            return None
        return "H" if self.fthg > self.ftag else ("A" if self.fthg < self.ftag else "D")

    @property
    def cards_h(self):
        if self.hy is None:
            return None
        return self.hy + (self.hr or 0)

    @property
    def cards_a(self):
        if self.ay is None:
            return None
        return self.ay + (self.ar or 0)


def _odds_block(row, prefix):
    d = {
        "1": _float(row.get(prefix + "H")),
        "X": _float(row.get(prefix + "D")),
        "2": _float(row.get(prefix + "A")),
        "O2.5": _float(row.get(prefix + ">2.5")),
        "U2.5": _float(row.get(prefix + "<2.5")),
    }
    return {k: v for k, v in d.items() if v and v > 1.0}


_KEYWORD_DIV = {
    "champions": "CL", "ucl": "CL",
}


def _guess_div_from_name(name):
    """Work out which league/competition a file belongs to when it has no
    Div column of its own, first by a known keyword in the file name (so
    'champions_league_matches.csv' -> CL), then by a code at the start of
    the name (e.g. 'CL_2024-25.csv' -> CL)."""
    low = name.lower()
    for kw, div in _KEYWORD_DIV.items():
        if kw in low:
            return div
    code = name.split("_")[0].split(".")[0].strip().upper()
    return code if code in LEAGUES else None


_DASH = re.compile(r"[-\u2010\u2011\u2012\u2013\u2014\u2015]")
_OF_PATTERN = re.compile(r"(\d+)\s*of\s*(\d+)", re.IGNORECASE)


def _shots_of(s):
    """Parse a 'X of Y' cell (e.g. '3 of 10') -> (X, Y), or (None, None)."""
    m = _OF_PATTERN.search(s or "")
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(2))


def _row_to_match_footystats(row, fallback_div=None):
    """FootyStats-style export: id, matchDate, Country, League, Season,
    homeTeam, awayTeam, referee, FTHG, FTAG, FTR."""
    league_text = (row.get("League") or "").strip().lower()
    div = "CL" if "champions league" in league_text else fallback_div
    if div not in LEAGUES:
        return None
    raw = (row.get("matchDate") or "").strip()
    d_part, _, t_part = raw.partition(" ")
    d = None
    for fmt in ("%d-%m-%y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            d = datetime.strptime(d_part, fmt).date()
            break
        except ValueError:
            continue
    home = (row.get("homeTeam") or "").strip()
    away = (row.get("awayTeam") or "").strip()
    if d is None or not home or not away:
        return None
    return Match(div=div, date=d, time=t_part.strip(), home=home, away=away,
                fthg=_int(row.get("FTHG")), ftag=_int(row.get("FTAG")))


def _row_to_match_footystats2(row, fallback_div=None):
    """The DNK.csv/SWZ.csv shape (FootyStats season dumps back to 2012):
    Country,League,Season,Date,Time,Home,Away,HG,AG,Res,PSCH...B365CH...
    Division comes from the filename guess (DNK/SWZ), odds from Max*/Avg*."""
    div = fallback_div
    if div not in LEAGUES:
        return None
    d = parse_date(row.get("Date"))
    home = (row.get("Home") or "").strip()
    away = (row.get("Away") or "").strip()
    if d is None or not home or not away:
        return None
    m = Match(div=div, date=d, time=(row.get("Time") or "").strip(),
              home=home, away=away,
              fthg=_int(row.get("HG")), ftag=_int(row.get("AG")))
    m.mkt = {"1": _float(row.get("AvgCH")), "X": _float(row.get("AvgCD")),
             "2": _float(row.get("AvgCA")),
             "O2.5": _float(row.get("AvgC>2.5")), "U2.5": _float(row.get("AvgC<2.5"))}
    m.mkt = {k: v for k, v in m.mkt.items() if v and v > 1.0}
    m.b365 = {"1": _float(row.get("B365CH")), "X": _float(row.get("B365CD")),
              "2": _float(row.get("B365CA"))}
    m.b365 = {k: v for k, v in m.b365.items() if v and v > 1.0}
    if not m.mkt:
        m.mkt = dict(m.b365)
    return m


def _row_to_match_richstats(row, fallback_div=None):
    """A per-match stats export with 'score' as one field ('1-3') and
    shots given as 'made of total' (e.g. '3 of 10' shots on target)."""
    div = fallback_div
    if div not in LEAGUES:
        return None
    d = parse_date(row.get("date"))
    home = (row.get("home_team") or "").strip()
    away = (row.get("away_team") or "").strip()
    score = (row.get("score") or "").strip()
    parts = [p.strip() for p in _DASH.split(score) if p.strip() != ""]
    if d is None or not home or not away or len(parts) != 2:
        return None
    fthg, ftag = _int(parts[0]), _int(parts[1])
    hst, hs = _shots_of(row.get("home_shots_on_target"))
    ast, as_ = _shots_of(row.get("away_shots_on_target"))
    return Match(div=div, date=d, time="", home=home, away=away, fthg=fthg, ftag=ftag,
                hs=hs, as_=as_, hst=hst, ast=ast)



def _row_to_match(row, fallback_div=None):
    div = (row.get("Div") or "").strip()
    if div not in LEAGUES:
        if fallback_div in LEAGUES:
            div = fallback_div
        else:
            return None
    d = parse_date(row.get("Date"))
    home = (row.get("HomeTeam") or "").strip()
    away = (row.get("AwayTeam") or "").strip()
    if d is None or not home or not away:
        return None
    m = Match(
        div=div, date=d, time=(row.get("Time") or "").strip(), home=home, away=away,
        fthg=_int(row.get("FTHG")), ftag=_int(row.get("FTAG")),
        hthg=_int(row.get("HTHG")), htag=_int(row.get("HTAG")),
        hs=_int(row.get("HS")), as_=_int(row.get("AS")),
        hst=_int(row.get("HST")), ast=_int(row.get("AST")),
        hf=_int(row.get("HF")), af=_int(row.get("AF")),
        hc=_int(row.get("HC")), ac=_int(row.get("AC")),
        hy=_int(row.get("HY")), ay=_int(row.get("AY")),
        hr=_int(row.get("HR")), ar=_int(row.get("AR")),
        hxg=_float(row.get("HxG")), axg=_float(row.get("AxG")),
    )
    m.b365 = _odds_block(row, "B365")
    m.mkt = _odds_block(row, "Avg") or dict(m.b365)
    return m


@dataclass
class LoadResult:
    played: List[Match]
    fixtures: List[Match]
    files: List[str]
    problems: List[str]


def _read_rows(path):
    for enc in ("utf-8-sig", "latin-1"):
        try:
            with open(path, newline="", encoding=enc) as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
    return []


def load_all(data_dir):
    played, fixtures = {}, {}
    files, problems = [], []
    for path in sorted(glob.glob(os.path.join(data_dir, "*.csv"))):
        rows = _read_rows(path)
        name = os.path.basename(path)
        if not rows:
            problems.append(f"{name}: empty or unreadable, skipped")
            continue
        cols = {(k or "").strip() for k in rows[0].keys()}
        if {"HomeTeam", "AwayTeam"} <= cols:
            # No FTHG/FTAG required: football-data.co.uk's fixtures.csv has no
            # score columns at all, and _row_to_match tolerates their absence
            # (scores become None, so the row counts as a fixture, not played).
            parser = _row_to_match
        elif {"homeTeam", "awayTeam", "FTHG", "FTAG", "matchDate"} <= cols:
            parser = _row_to_match_footystats
        elif {"home_team", "away_team", "score"} <= cols:
            parser = _row_to_match_richstats
        elif {"Home", "Away", "HG", "AG", "Date"} <= cols:
            parser = _row_to_match_footystats2
        else:
            problems.append(f"{name}: column layout not recognised, skipped")
            continue
        guess = _guess_div_from_name(name)
        files.append(name)
        for row in rows:
            m = parser({(k or "").strip(): v for k, v in row.items()}, fallback_div=guess)
            if m is None:
                continue
            key = (m.div, m.date, m.home, m.away)
            if m.played:
                played[key] = m
            else:
                fixtures[key] = m
    for key in list(fixtures):
        if key in played:
            del fixtures[key]
    p = sorted(played.values(), key=lambda x: (x.date, x.div, x.home))
    f = sorted(fixtures.values(), key=lambda x: (x.date, x.time, x.div, x.home))
    return LoadResult(p, f, files, problems)


def resolve_team(name, candidates):
    """Match a typed or differently spelled team name to a known one."""
    if not name:
        return None
    low = {c.lower(): c for c in candidates}
    if name.lower() in low:
        return low[name.lower()]
    hit = difflib.get_close_matches(name.lower(), list(low), n=1, cutoff=0.72)
    return low[hit[0]] if hit else None


_FOLD_MAP = str.maketrans({
    "ı": "i", "İ": "i", "ø": "o", "Ø": "o", "đ": "d", "Đ": "d",
    "ð": "d", "Ð": "d", "ł": "l", "Ł": "l", "ß": "ss",
    "æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe",
})


def _fold(text):
    """Lower-case, accents transliterated, collapsed to single spaces.

    Used to match provider team names (API-Football/Odds API/TheSportsDB
    spellings) onto the app's own club names. Referenced by oddsfeed and
    crest_fetch; defined here so it exists exactly once."""
    folded = "".join(c for c in unicodedata.normalize("NFKD", text or "")
                     if not unicodedata.combining(c))
    folded = folded.translate(_FOLD_MAP).lower()
    return " ".join(re.findall(r"[a-z0-9]+", folded))


def crest_slug(name):
    """File stem for a club's crest image: lower-case letters/digits only.

    Must match web/components/Manifest.tsx (crestSlug) and
    tools/fetch_crests.py (slug) exactly, so the browser manifest, the
    /crest/{name} route in server/app.py and the files on disk all agree.
    """
    return "".join(ch for ch in (name or "").lower() if "a" <= ch <= "z" or "0" <= ch <= "9")


def append_live_result(data_dir, m):
    """Save a match finished via the Live Scores feature into the data folder,
    in the same column layout as a football-data.co.uk file, so it shows up
    through the normal loader (and survives restarting the app)."""
    path = os.path.join(data_dir, LIVE_RESULTS_FILE)
    is_new = not os.path.exists(path)
    fieldnames = ["Div", "Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG",
                 "HTHG", "HTAG"]
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        if is_new:
            w.writeheader()
        w.writerow({
            "Div": m.div, "Date": m.date.strftime("%d/%m/%Y"), "Time": m.time or "",
            "HomeTeam": m.home, "AwayTeam": m.away, "FTHG": m.fthg, "FTAG": m.ftag,
            "HTHG": m.hthg if m.hthg is not None else "",
            "HTAG": m.htag if m.htag is not None else "",
        })
