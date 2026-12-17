"""Real bookmaker prices for UPCOMING fixtures, via The Odds API.

Why this exists
---------------
Every slip leg has quoted a FAIR price - one divided by the model's probability
- because nothing supplied a bookmaker price for a match that has not happened
yet. TheSportsDB, which provides the fixture list, carries no odds at all, and
the free API-Football plan cannot see the current season's fixture list, so
there was no id to ask about. A fair price is honest but it is not a price
anyone can take: it says what the model believes, not what the market will pay.

The Odds API is built for exactly this, and its free tier allows 500 credits a
month. Each call costs one credit per market per region, so asking fourteen
leagues for the match-winner market once a day costs about 420 credits a
month - inside the allowance.

HOW IT FITS IN
--------------
Nothing downstream needed changing. The loader already reads AvgCH/AvgCD/
AvgCA and B365CH/... from any CSV into Match.mkt and Match.b365, and the slip
builder already marks a leg `priced` when one of those carries a value. So
this module's only job is to fetch prices and write them into
_upcoming_fixtures.csv in the columns the loader was always looking for.

WHAT IS NOT HERE
----------------
No corners, bookings or shots prices. The Odds API carries h2h, handicap and
totals only, and no free feed anywhere carries the rest. A slip leg on those
markets keeps its fair price and says so, rather than being given a number
nobody quoted.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from . import dataio

BASE = "https://api.the-odds-api.com/v4"
KEY_ENV = "LICER_ODDS_API_KEY"
CACHE_FILE = "market_odds.json"

# This app's division code -> the sport key The Odds API uses.
#
# The keys are checked against the provider's own /sports list at run time
# rather than trusted blindly, because a typo here fails silently in the worst
# way: no prices, no error, slips quietly going back to fair odds.
SPORT_KEYS = {
    "E0": "soccer_epl",
    "SP1": "soccer_spain_la_liga",
    "I1": "soccer_italy_serie_a",
    "D1": "soccer_germany_bundesliga",
    "F1": "soccer_france_ligue_one",
    "SC0": "soccer_scotland_premiership",
    "T1": "soccer_turkey_super_lig",
    "B1": "soccer_belgium_first_division",
    "P1": "soccer_portugal_primeira_liga",
    "N1": "soccer_netherlands_eredivisie",
    "DNK": "soccer_denmark_superliga",
    "SWZ": "soccer_swiss_super_league",
    "G1": "soccer_greece_super_league",
    "CL": "soccer_uefa_champs_league",
}


class OddsError(Exception):
    """Anything that stops prices being fetched."""


def key_chain(settings):
    """All Odds API keys configured, in order (environment, then Settings),
    splitting comma/whitespace-separated values into a fallback chain."""
    import re as _re
    chain = []
    for src in (os.environ.get(KEY_ENV), settings.get("odds_api_key")):
        for k in _re.split(r"[,\s]+", src or ""):
            k = k.strip()
            if k and k not in chain:
                chain.append(k)
    return chain


def stored_key(settings):
    """First key in the chain (environment wins, as before)."""
    chain = key_chain(settings)
    return chain[0] if chain else ""


def _as_chain(api_key):
    if isinstance(api_key, str):
        return [api_key] if api_key else []
    return [k for k in (api_key or []) if k]


def _get(path, api_key, params=None, timeout=15):
    url = BASE + path
    # apiKey must ride on EVERY request - /sports included (it previously
    # went out unauthenticated whenever no other params were passed).
    url += "?" + urllib.parse.urlencode({**(params or {}), "apiKey": api_key})
    req = urllib.request.Request(url, headers={"User-Agent": "LiCeR-720+"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")), dict(r.headers)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:200]
        if exc.code == 401:
            raise OddsError("The Odds API key was rejected.")
        if exc.code == 429:
            raise OddsError("Out of credits for the month. They reset on the 1st.")
        raise OddsError(f"The Odds API said {exc.code}: {body}")
    except Exception as exc:
        raise OddsError(f"Could not reach The Odds API: {exc}")


def _get_chain(path, keys, params=None, timeout=15):
    """Try each key in order; rotate on rejection (401) or exhausted
    credits (429). `keys` may be a single key or a chain list."""
    chain = _as_chain(keys) or [""]
    last = None
    for idx, k in enumerate(chain):
        try:
            return _get(path, k, params=params, timeout=timeout)
        except OddsError as exc:
            last = exc
            msg = str(exc)
            if idx < len(chain) - 1 and ("rejected" in msg or "Out of credits" in msg):
                continue
            raise
    raise last


def available_sports(api_key):
    """Every sport key the provider currently offers. Free - costs no credit."""
    data, _ = _get_chain("/sports", api_key)
    return {s["key"] for s in data} if isinstance(data, list) else set()


def _num(text):
    """An outcome price, or None if it is not usable.

    American odds are the only negative prices that exist (-150 means 1.667),
    and decimal odds are always above 1. That is the whole discriminator.

    It is tempting to treat "under 100" as the sign of American odds instead.
    Do not: every ordinary decimal price is under 100, so that rule turns
    Arsenal's 1.85 into 55.05 and quietly poisons every price in the file. The
    first version of this function did exactly that, and it was caught only by
    running a real-shaped payload through it and reading the numbers.
    """
    try:
        v = float(text)
    except (TypeError, ValueError):
        return None
    if v < 0:                        # American: -150 is 1.667
        return 1 + 100 / abs(v)
    return v if v > 1.0 else None


def parse_event(event):
    """One fixture's prices, averaged across the UK bookmakers.

    Averaging rather than taking the best price: a single firm quoting 1.02 on
    a side is a mistake or a stale feed, and one firm's number is not "the
    market". The shape returned matches _odds_block exactly, which is what the
    loader writes straight into Match.mkt.
    """
    home, away = event.get("home_team") or "", event.get("away_team") or ""
    h2h = {"1": [], "X": [], "2": []}
    totals = {"O2.5": [], "U2.5": []}
    for book in event.get("bookmakers") or []:
        for market in book.get("markets") or []:
            key = market.get("key")
            for out in market.get("outcomes") or []:
                price = _num(out.get("price"))
                if price is None:
                    continue
                name = out.get("name") or ""
                if key == "h2h":
                    if name == home:
                        h2h["1"].append(price)
                    elif name == away:
                        h2h["2"].append(price)
                    elif name in ("Draw", "Tie"):
                        h2h["X"].append(price)
                elif key == "totals":
                    point = out.get("point")
                    # Only the 2.5 line is used: it is the one the loader's
                    # O2.5/U2.5 columns hold, and quietly substituting a
                    # different line would price a market nobody quoted.
                    if point is None or abs(point - 2.5) > 1e-6:
                        continue
                    if name == "Over":
                        totals["O2.5"].append(price)
                    elif name == "Under":
                        totals["U2.5"].append(price)
    out = {}
    for group in (h2h, totals):
        for k, vals in group.items():
            if vals:
                out[k] = round(sum(vals) / len(vals), 3)
    return out


def fetch_markets(api_key, divs=None, region="uk", markets="h2h,totals"):
    """(fixture key -> prices, credit cost) for the given divisions.

    One request per league, so cost is len(divs) x markets x regions. Nothing
    is fetched for a sport the provider does not list, and that is reported
    rather than swallowed - a league quietly returning no prices is
    indistinguishable from one nobody is asking about.
    """
    sports = available_sports(api_key)
    wanted = [d for d in (divs or SPORT_KEYS) if d in SPORT_KEYS]
    unknown = [d for d in wanted if SPORT_KEYS[d] not in sports]
    usable = [d for d in wanted if SPORT_KEYS[d] in sports]

    prices = {}
    for div in usable:
        data, headers = _get_chain(f"/sports/{SPORT_KEYS[div]}/odds", api_key,
                             {"regions": region, "markets": markets,
                              "oddsFormat": "decimal", "dateFormat": "iso"})
        if not isinstance(data, list):
            continue
        for event in data:
            p = parse_event(event)
            if p:
                key = (div, dataio._fold(event.get("home_team") or ""),
                       dataio._fold(event.get("away_team") or ""))
                prices[key] = p
    used = int(headers.get("x-requests-used") or 0) if usable else 0
    return prices, used, unknown


def _cache_path(data_dir):
    return os.path.join(data_dir, CACHE_FILE)


def load_cache(data_dir):
    try:
        with open(_cache_path(data_dir), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_cache(data_dir, payload):
    path = _cache_path(data_dir)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        os.replace(tmp, path)
    except OSError:
        pass