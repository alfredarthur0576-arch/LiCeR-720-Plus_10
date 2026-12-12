"""
LiCeR-720+ prediction model.

For every league we estimate, from real past results:
  * an ATTACK rating and a DEFENCE rating for each team (opponent-adjusted),
  * a home-advantage factor for the league,
with recent matches counting more than old ones (exponential decay).
Expected goals for a match are then turned into a full score-probability
table (Poisson + Dixon-Coles low-score correction), and every market
(1X2, double chance, over/under, BTTS, ...) is read off that table.

Corners and cards use the same rating method on their own counts, with a
negative-binomial spread. Those markets are noisier: treat them as lower
confidence (the Model Check page tells you how they did on past matches).
"""
import math
from collections import defaultdict
from datetime import timedelta

from .config import MODEL_PARAMS


# ----------------------------------------------------------------------------
# Rating fit
# ----------------------------------------------------------------------------
class Ratings:
    def __init__(self, att, dfn, ha, a0, n):
        self.att = att      # team -> attack strength (goals per game vs average defence)
        self.dfn = dfn      # team -> defence factor (1 = average, <1 = concedes less)
        self.ha = ha        # home advantage multiplier
        self.a0 = a0        # average away-side rate (baseline)
        self.n = n          # team -> number of matches in the training window

    def rate(self, home, away, shrink=1.0):
        """Expected home / away values. shrink < 1 pulls both teams toward average
        (used for markets where team differences are hard to predict)."""
        a0 = self.a0
        ah = self.att.get(home, a0)
        aa = self.att.get(away, a0)
        dh = self.dfn.get(home, 1.0)
        da = self.dfn.get(away, 1.0)
        if shrink != 1.0:
            ah = a0 * (ah / a0) ** shrink
            aa = a0 * (aa / a0) ** shrink
            dh = dh ** shrink
            da = da ** shrink
        return self.ha * ah * da, aa * dh


def _weight(asof, d, half_life):
    age = max(0, (asof - d).days)
    return 0.5 ** (age / half_life) if half_life else 1.0


def fit_ratings(rows, asof, half_life=300.0, prior_k=6.0, iters=60):
    """rows: list of (date, home, away, home_value, away_value)."""
    if not rows:
        return Ratings({}, {}, 1.2, 1.2, {})
    data = []
    sw = sh = sa = 0.0
    n = defaultdict(int)
    for d, h, a, gh, ga in rows:
        w = _weight(asof, d, half_life)
        data.append((w, h, a, gh, ga))
        sw += w
        sh += w * gh
        sa += w * ga
        n[h] += 1
        n[a] += 1
    a0 = max(sa / sw, 0.05)
    ha = max(sh / sw, 0.05) / a0
    teams = list(n)
    att = {t: a0 for t in teams}
    dfn = {t: 1.0 for t in teams}
    for _ in range(iters):
        S = defaultdict(float)
        E = defaultdict(float)
        for w, h, a, gh, ga in data:
            S[h] += w * gh
            E[h] += w * ha * dfn[a]
            S[a] += w * ga
            E[a] += w * dfn[h]
        for t in teams:
            att[t] = (S[t] + prior_k * a0) / (E[t] + prior_k)
        C = defaultdict(float)
        F = defaultdict(float)
        for w, h, a, gh, ga in data:
            C[h] += w * ga
            F[h] += w * att[a]
            C[a] += w * gh
            F[a] += w * ha * att[h]
        for t in teams:
            dfn[t] = (C[t] + prior_k * a0) / (F[t] + prior_k * a0)
        num = sum(w * gh for w, h, a, gh, ga in data)
        den = sum(w * att[h] * dfn[a] for w, h, a, gh, ga in data)
        if den > 0:
            ha = num / den
        m = sum(dfn.values()) / len(dfn)
        for t in teams:
            dfn[t] /= m
            att[t] *= m
    return Ratings(att, dfn, ha, a0, dict(n))


def dispersion(rows, ratings, asof, half_life, shrink=1.0):
    """Variance-to-mean ratio of match totals around the model's expectation."""
    num = den = 0.0
    for d, h, a, gh, ga in rows:
        mh, ma = ratings.rate(h, a, shrink)
        m = mh + ma
        if m <= 0:
            continue
        w = _weight(asof, d, half_life)
        num += w * ((gh + ga - m) ** 2) / m
        den += w
    return max(1.0, num / den) if den else 1.0


# ----------------------------------------------------------------------------
# Distributions
# ----------------------------------------------------------------------------
def poisson_pmf(lam, kmax):
    lam = max(lam, 1e-9)
    p = [math.exp(-lam)]
    for k in range(1, kmax + 1):
        p.append(p[-1] * lam / k)
    return p


def count_pmf(mean, disp, kmax):
    """Poisson when the spread is normal, negative binomial when it is wider."""
    mean = max(mean, 1e-9)
    if disp <= 1.03:
        return poisson_pmf(mean, kmax)
    r = mean / (disp - 1.0)
    p = 1.0 / disp
    out = []
    for k in range(kmax + 1):
        lg = math.lgamma(k + r) - math.lgamma(k + 1) - math.lgamma(r)
        out.append(math.exp(lg + r * math.log(p) + k * math.log(1 - p)))
    return out


def score_matrix(lh, la, rho=-0.05, kmax=10):
    ph = poisson_pmf(lh, kmax)
    pa = poisson_pmf(la, kmax)
    P = [[ph[i] * pa[j] for j in range(kmax + 1)] for i in range(kmax + 1)]
    # Dixon-Coles correction: 0-0 and 1-1 a bit more likely, 1-0 and 0-1 a bit less
    P[0][0] *= max(0.0, 1 - lh * la * rho)
    P[0][1] *= max(0.0, 1 + lh * rho)
    P[1][0] *= max(0.0, 1 + la * rho)
    P[1][1] *= max(0.0, 1 - rho)
    tot = sum(sum(r) for r in P)
    return [[x / tot for x in r] for r in P]


def _sum(P, cond):
    return sum(P[i][j] for i in range(len(P)) for j in range(len(P[0])) if cond(i, j))


def over_from_pmf(pmf, line):
    return sum(p for k, p in enumerate(pmf) if k > line)


def _lines_around(mean, count=4, step=1.0):
    base = math.floor(mean) + 0.5
    start = base - (count // 2) * step
    lines = [start + i * step for i in range(count)]
    return [x for x in lines if x >= 0.5]


# ----------------------------------------------------------------------------
# League model
# ----------------------------------------------------------------------------
class LeagueModel:
    def __init__(self, matches, asof, params=None, extras=True):
        p = dict(MODEL_PARAMS)
        p.update(params or {})
        self.p = p
        self.asof = asof
        train = [m for m in matches if m.played and m.date < asof]
        self.n_train = len(train)
        hl, k, it = p["half_life"], p["prior_k"], p["iters"]

        self.goals = fit_ratings(
            [(m.date, m.home, m.away, m.fthg, m.ftag) for m in train], asof, hl, k, it)

        if extras:
            rc = [(m.date, m.home, m.away, m.hc, m.ac) for m in train
                  if m.hc is not None and m.ac is not None]
            self.corners = fit_ratings(rc, asof, hl, k, it)
            self.disp_corners = dispersion(rc, self.corners, asof, hl, p["shrink_corners"])
            rk = [(m.date, m.home, m.away, m.cards_h, m.cards_a) for m in train
                  if m.cards_h is not None and m.cards_a is not None]
            self.cards = fit_ratings(rk, asof, hl, k, it)
            self.disp_cards = dispersion(rk, self.cards, asof, hl, p["shrink_cards"])
        else:
            self.corners = self.cards = None
            self.disp_corners = self.disp_cards = 1.0

        # share of goals scored in the first half
        fh_h = ft_h = fh_a = ft_a = 0
        for m in train:
            if m.hthg is not None and m.htag is not None:
                fh_h += m.hthg
                ft_h += m.fthg
                fh_a += m.htag
                ft_a += m.ftag
        self.share_h = (fh_h / ft_h) if ft_h else 0.44
        self.share_a = (fh_a / ft_a) if ft_a else 0.44

    # -- helpers ------------------------------------------------------------
    def teams(self):
        return sorted(self.goals.att)

    def knows(self, team):
        return team in self.goals.att

    def matches_played(self, team):
        return self.goals.n.get(team, 0)

    def strength(self, team):
        """Attack and defence indices: 1.00 = league average, higher = better."""
        g = self.goals
        att = g.att.get(team, g.a0) / g.a0 if g.a0 else 1.0
        dfn = g.dfn.get(team, 1.0)
        return att, (1.0 / dfn if dfn else 1.0)

    # -- prediction ---------------------------------------------------------
    def predict(self, home, away):
        lh, la = self.goals.rate(home, away)
        st = self.p["shrink_totals"]
        lht, lat = self.goals.rate(home, away, st)
        rho = self.p["rho"]
        P = score_matrix(lh, la, rho)          # results, correct score
        Pt = score_matrix(lht, lat, rho)       # totals, BTTS, team goals
        rows = []

        def add(group, code, sel, label, prob):
            rows.append({"group": group, "code": code, "sel": sel,
                         "label": label, "prob": max(0.0, min(1.0, prob))})

        ph = _sum(P, lambda i, j: i > j)
        pd = _sum(P, lambda i, j: i == j)
        pa = _sum(P, lambda i, j: i < j)
        add("Match Result", "1X2", "1", f"1  {home}", ph)
        add("Match Result", "1X2", "X", "X  Draw", pd)
        add("Match Result", "1X2", "2", f"2  {away}", pa)
        add("Double Chance", "DC", "1X", f"1X  {home} or draw", ph + pd)
        add("Double Chance", "DC", "12", "12  Either team wins", ph + pa)
        add("Double Chance", "DC", "X2", f"X2  Draw or {away}", pd + pa)

        for line in (0.5, 1.5, 2.5, 3.5, 4.5):
            o = _sum(Pt, lambda i, j, l=line: i + j > l)
            add("Total Goals", f"OU{line}", "Over", f"Over {line}", o)
            add("Total Goals", f"OU{line}", "Under", f"Under {line}", 1 - o)

        btts = _sum(Pt, lambda i, j: i >= 1 and j >= 1)
        add("Both Teams To Score", "BTTS", "Yes", "BTTS - Yes", btts)
        add("Both Teams To Score", "BTTS", "No", "BTTS - No", 1 - btts)

        for line in (0.5, 1.5):
            oh = _sum(Pt, lambda i, j, l=line: i > l)
            oa = _sum(Pt, lambda i, j, l=line: j > l)
            add("Team Goals", f"HTG{line}", "Over", f"{home} over {line}", oh)
            add("Team Goals", f"HTG{line}", "Under", f"{home} under {line}", 1 - oh)
            add("Team Goals", f"ATG{line}", "Over", f"{away} over {line}", oa)
            add("Team Goals", f"ATG{line}", "Under", f"{away} under {line}", 1 - oa)

        g01 = _sum(Pt, lambda i, j: i + j <= 1)
        g23 = _sum(Pt, lambda i, j: 2 <= i + j <= 3)
        g4 = _sum(Pt, lambda i, j: i + j >= 4)
        add("Goals Range", "GR", "0-1", "0-1 goals", g01)
        add("Goals Range", "GR", "2-3", "2-3 goals", g23)
        add("Goals Range", "GR", "4+", "4 or more goals", g4)

        flat = sorted(((P[i][j], i, j) for i in range(len(P)) for j in range(len(P[0]))),
                      reverse=True)[:6]
        top_scores = [(f"{i}-{j}", p) for p, i, j in flat]
        for s, p in top_scores[:5]:
            add("Correct Score", "CS", s, f"Score {s}", p)

        # first half
        Pf = score_matrix(lh * self.share_h, la * self.share_a, rho)
        f1 = _sum(Pf, lambda i, j: i > j)
        fx = _sum(Pf, lambda i, j: i == j)
        f2 = _sum(Pf, lambda i, j: i < j)
        add("First Half", "H1X2", "1", f"1st half: {home}", f1)
        add("First Half", "H1X2", "X", "1st half: Draw", fx)
        add("First Half", "H1X2", "2", f"1st half: {away}", f2)
        Pft = score_matrix(lht * self.share_h, lat * self.share_a, rho)
        for line in (0.5, 1.5):
            o = _sum(Pft, lambda i, j, l=line: i + j > l)
            add("First Half", f"HOU{line}", "Over", f"1st half over {line}", o)
            add("First Half", f"HOU{line}", "Under", f"1st half under {line}", 1 - o)

        # corners
        exp_c = exp_k = 0.0
        pmf_c = pmf_k = None
        if self.corners is not None:
            ch, ca = self.corners.rate(home, away, self.p["shrink_corners"])
            exp_c = ch + ca
            pmf_c = count_pmf(exp_c, self.disp_corners, 45)
            for line in _lines_around(exp_c):
                o = over_from_pmf(pmf_c, line)
                add("Corners", f"COR{line}", "Over", f"Corners over {line}", o)
                add("Corners", f"COR{line}", "Under", f"Corners under {line}", 1 - o)

            # cards (yellow + red)
            kh, ka = self.cards.rate(home, away, self.p["shrink_cards"])
            exp_k = kh + ka
            pmf_k = count_pmf(exp_k, self.disp_cards, 25)
            for line in _lines_around(exp_k):
                o = over_from_pmf(pmf_k, line)
                add("Cards", f"CRD{line}", "Over", f"Cards over {line}", o)
                add("Cards", f"CRD{line}", "Under", f"Cards under {line}", 1 - o)

        nh = self.matches_played(home)
        na = self.matches_played(away)
        low = min(nh, na)
        conf = "High" if low >= 25 else ("Medium" if low >= 12 else "Low")
        return {
            "home": home, "away": away, "lam_h": lh, "lam_a": la,
            "exp_corners": exp_c, "exp_cards": exp_k,
            "pmf_corners": pmf_c, "pmf_cards": pmf_k,
            "rows": rows, "top_scores": top_scores,
            "p_home": ph, "p_draw": pd, "p_away": pa,
            "p_btts": btts,
            "p_over25": _sum(Pt, lambda i, j: i + j > 2.5),
            "n_home": nh, "n_away": na, "confidence": conf,
            "known_home": self.knows(home), "known_away": self.knows(away),
        }
