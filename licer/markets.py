"""Settle a market against a finished match, plus odds / value helpers."""
import re

_LINE = re.compile(r"^(OU|HOU|HTG|ATG|COR|CRD)(\d+(?:\.\d+)?)$")


def _over_under(value, line, sel):
    if value is None:
        return None
    if sel == "Over":
        return "Won" if value > line else "Lost"
    if sel == "Under":
        return "Won" if value < line else "Lost"
    return None


def evaluate(code, sel, m):
    """Return 'Won', 'Lost' or None (None = cannot tell from the data we have)."""
    if not m.played:
        return None
    res = m.result
    if code == "1X2":
        return "Won" if {"1": "H", "X": "D", "2": "A"}.get(sel) == res else "Lost"
    if code == "DC":
        ok = {"1X": ("H", "D"), "12": ("H", "A"), "X2": ("D", "A")}.get(sel)
        return None if ok is None else ("Won" if res in ok else "Lost")
    if code == "BTTS":
        both = m.fthg > 0 and m.ftag > 0
        return "Won" if (both if sel == "Yes" else not both) else "Lost"
    if code == "GR":
        t = m.fthg + m.ftag
        ok = {"0-1": t <= 1, "2-3": 2 <= t <= 3, "4+": t >= 4}.get(sel)
        return None if ok is None else ("Won" if ok else "Lost")
    if code == "CS":
        return "Won" if sel == f"{m.fthg}-{m.ftag}" else "Lost"
    if code == "H1X2":
        if m.hthg is None or m.htag is None:
            return None
        r = "H" if m.hthg > m.htag else ("A" if m.hthg < m.htag else "D")
        return "Won" if {"1": "H", "X": "D", "2": "A"}.get(sel) == r else "Lost"
    mt = _LINE.match(code or "")
    if not mt:
        return None
    kind, line = mt.group(1), float(mt.group(2))
    if kind == "OU":
        return _over_under(m.fthg + m.ftag, line, sel)
    if kind == "HOU":
        if m.hthg is None or m.htag is None:
            return None
        return _over_under(m.hthg + m.htag, line, sel)
    if kind == "HTG":
        return _over_under(m.fthg, line, sel)
    if kind == "ATG":
        return _over_under(m.ftag, line, sel)
    if kind == "COR":
        if m.hc is None or m.ac is None:
            return None
        return _over_under(m.hc + m.ac, line, sel)
    if kind == "CRD":
        if m.cards_h is None or m.cards_a is None:
            return None
        return _over_under(m.cards_h + m.cards_a, line, sel)
    return None


def result_text(m):
    """Short text of the final score (with half-time when known)."""
    txt = f"{m.fthg}-{m.ftag}"
    if m.hthg is not None and m.htag is not None:
        txt += f" (HT {m.hthg}-{m.htag})"
    return txt


# ---------------------------------------------------------------------------
# Odds and value
# ---------------------------------------------------------------------------
def fair_odds(prob):
    return (1.0 / prob) if prob and prob > 0 else 0.0


def remove_margin(odds):
    """Turn a set of odds (e.g. 1, X, 2) into probabilities that add to 100%."""
    inv = [1.0 / o for o in odds if o and o > 1.0]
    if len(inv) != len(odds) or not inv:
        return None
    s = sum(inv)
    return [x / s for x in inv]


def bookmaker_margin(odds):
    inv = [1.0 / o for o in odds if o and o > 1.0]
    return (sum(inv) - 1.0) if len(inv) == len(odds) and inv else None


def edge(prob, odds):
    """Expected profit per 1 staked if the model probability is right."""
    if not odds or odds <= 1.0:
        return None
    return prob * odds - 1.0


def verdict(e):
    """Plain wording. NOTE: in past-match tests, prices the model 'liked'
    still lost money on average, so this is a second opinion, not a signal."""
    if e is None:
        return ""
    if e >= 0.05:
        return "MODEL LIKES IT"
    if e >= -0.03:
        return "ABOUT FAIR"
    return "PRICE TOO SHORT"
