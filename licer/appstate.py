"""Everything the screens need, in one place (no GUI code in here)."""
import json
import os
from datetime import timedelta

from . import dataio
from .config import (DATA_DIR, DB_PATH, LEAGUES, MODEL_PARAMS, SECURITY_PATH,
                     SETTINGS_PATH)
from .history import History
from .model import LeagueModel
from .security import PasskeyLock

DEFAULT_SETTINGS = {"idle_minutes": 10, "default_stake": 0.0, "dark_mode": True,
                    "live_enabled": False, "live_api_key": "", "live_poll_minutes": 3}


class AppState:
    def __init__(self, data_dir=DATA_DIR, db_path=DB_PATH,
                 security_path=SECURITY_PATH, settings_path=SETTINGS_PATH):
        self.data_dir = data_dir
        self.settings_path = settings_path
        self.history = History(db_path)
        self.lock = PasskeyLock(security_path)
        self.settings = dict(DEFAULT_SETTINGS)
        try:
            with open(settings_path, "r", encoding="utf-8") as f:
                self.settings.update(json.load(f))
        except (OSError, ValueError):
            pass
        self.played, self.fixtures, self.files, self.problems = [], [], [], []
        self.by_div = {}
        self._models = {}
        self.asof = None
        self.reload()

    # -- settings ------------------------------------------------------
    def set_setting(self, key, value):
        self.settings[key] = value
        try:
            with open(self.settings_path, "w", encoding="utf-8") as f:
                json.dump(self.settings, f)
        except OSError:
            pass

    # -- data ----------------------------------------------------------
    def reload(self):
        res = dataio.load_all(self.data_dir)
        self.played, self.fixtures = res.played, res.fixtures
        self.files, self.problems = res.files, res.problems
        self.by_div = {}
        for m in self.played:
            self.by_div.setdefault(m.div, []).append(m)
        self._models = {}
        if self.played:
            self.asof = max(m.date for m in self.played) + timedelta(days=1)
        else:
            self.asof = None

    def leagues(self):
        return [d for d in LEAGUES if d in self.by_div]

    def league_name(self, div):
        return LEAGUES.get(div, div)

    def last_date(self, div=None):
        ms = self.by_div.get(div, []) if div else self.played
        return max((m.date for m in ms), default=None)

    def current_season(self, div):
        ms = self.by_div.get(div, [])
        return ms[-1].season if ms else None

    def teams(self, div):
        """Teams playing in the current season of a league."""
        season = self.current_season(div)
        names = set()
        for m in self.by_div.get(div, []):
            if m.season == season:
                names.add(m.home)
                names.add(m.away)
        for f in self.fixtures:
            if f.div == div and dataio.season_of(f.date) == season:
                names.add(f.home)
                names.add(f.away)
        return sorted(names)

    def all_team_names(self):
        return sorted({t for d in self.leagues() for t in self.teams(d)})

    def fixtures_for(self, div=None):
        return [f for f in self.fixtures if (div is None or f.div == div)]

    # -- model ---------------------------------------------------------
    def model_params(self):
        """Active model parameters: the settings override (set by an explicit
        Re-tune -> Apply) or the shipped defaults in config.MODEL_PARAMS."""
        over = self.settings.get("model_params")
        if isinstance(over, dict) and over:
            merged = dict(MODEL_PARAMS)
            merged.update(over)
            return merged
        return dict(MODEL_PARAMS)

    def params_hash(self):
        import hashlib, json
        blob = json.dumps(self.model_params(), sort_keys=True)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]

    def model(self, div):
        if div not in self._models:
            self._models[div] = LeagueModel(self.by_div[div], self.asof, self.model_params())
        return self._models[div]

    def predict(self, div, home, away):
        p = self.model(div).predict(home, away)
        p["div"] = div
        p["league"] = self.league_name(div)
        return p

    # -- tables and profiles -------------------------------------------
    def table(self, div):
        season = self.current_season(div)
        rec = {}
        for m in self.by_div.get(div, []):
            if m.season != season:
                continue
            for t in (m.home, m.away):
                rec.setdefault(t, {"team": t, "p": 0, "w": 0, "d": 0, "l": 0,
                                   "gf": 0, "ga": 0, "pts": 0, "form": []})
            h, a = rec[m.home], rec[m.away]
            h["p"] += 1
            a["p"] += 1
            h["gf"] += m.fthg
            h["ga"] += m.ftag
            a["gf"] += m.ftag
            a["ga"] += m.fthg
            if m.fthg > m.ftag:
                h["w"] += 1; h["pts"] += 3; a["l"] += 1
                h["form"].append("W"); a["form"].append("L")
            elif m.fthg < m.ftag:
                a["w"] += 1; a["pts"] += 3; h["l"] += 1
                h["form"].append("L"); a["form"].append("W")
            else:
                h["d"] += 1; a["d"] += 1; h["pts"] += 1; a["pts"] += 1
                h["form"].append("D"); a["form"].append("D")
        rows = list(rec.values())
        for r in rows:
            r["gd"] = r["gf"] - r["ga"]
            r["form"] = "".join(r["form"][-5:])
        rows.sort(key=lambda r: (-r["pts"], -r["gd"], -r["gf"], r["team"]))
        return rows

    def team_matches(self, div, team):
        return [m for m in self.by_div.get(div, []) if team in (m.home, m.away)]

    def recent_results(self, div, n=10):
        return list(reversed(self.by_div.get(div, [])[-n:]))

    def recent_for_team(self, div, team, n=8):
        out = []
        for m in reversed(self.team_matches(div, team)[-n:]):
            home = m.home == team
            gf, ga = (m.fthg, m.ftag) if home else (m.ftag, m.fthg)
            res = "W" if gf > ga else ("L" if gf < ga else "D")
            out.append({"date": m.date.isoformat(), "venue": "H" if home else "A",
                        "opp": m.away if home else m.home, "score": f"{gf}-{ga}",
                        "res": res})
        return out

    def team_profile(self, div, team, n=10):
        """Averages over the team's last n matches (all venues)."""
        ms = self.team_matches(div, team)[-n:]

        def avg(vals):
            vals = [v for v in vals if v is not None]
            return (sum(vals) / len(vals)) if vals else None

        gf, ga, sf, sa, tf, ta, cf, ca, cd, xf, xa = ([] for _ in range(11))
        btts = over25 = clean = w = d = l = 0
        for m in ms:
            home = m.home == team
            g_f, g_a = (m.fthg, m.ftag) if home else (m.ftag, m.fthg)
            gf.append(g_f); ga.append(g_a)
            sf.append(m.hs if home else m.as_); sa.append(m.as_ if home else m.hs)
            tf.append(m.hst if home else m.ast); ta.append(m.ast if home else m.hst)
            cf.append(m.hc if home else m.ac); ca.append(m.ac if home else m.hc)
            cd.append(m.cards_h if home else m.cards_a)
            xf.append(m.hxg if home else m.axg); xa.append(m.axg if home else m.hxg)
            btts += 1 if g_f > 0 and g_a > 0 else 0
            over25 += 1 if g_f + g_a > 2.5 else 0
            clean += 1 if g_a == 0 else 0
            if g_f > g_a: w += 1
            elif g_f < g_a: l += 1
            else: d += 1
        k = len(ms) or 1
        return {
            "matches": len(ms), "w": w, "d": d, "l": l,
            "form": "".join(r["res"] for r in reversed(self.recent_for_team(div, team, 5))),
            "gf": avg(gf), "ga": avg(ga),
            "shots_for": avg(sf), "shots_against": avg(sa),
            "sot_for": avg(tf), "sot_against": avg(ta),
            "corners_for": avg(cf), "corners_against": avg(ca),
            "cards": avg(cd),
            "xg_for": avg(xf), "xg_against": avg(xa),
            "btts_pct": btts / k * 100, "over25_pct": over25 / k * 100,
            "clean_pct": clean / k * 100,
        }

    def h2h(self, div, home, away, n=8):
        out = []
        for m in reversed(self.by_div.get(div, [])):
            if {m.home, m.away} == {home, away}:
                out.append({"date": m.date.isoformat(), "home": m.home,
                            "away": m.away, "score": f"{m.fthg}-{m.ftag}"})
            if len(out) >= n:
                break
        return out

    def ai_context(self, div, home, away, match_date, pred):
        """Everything AIService.analyse() hands to the model for one match.

        Assembled from the helpers above, so the AI commentary describes the
        same match (prediction, profiles, recent form, head-to-head and the
        current table) that the rest of the app is showing.
        """
        table = self.table(div)
        by_team = {r["team"]: r for r in table}
        position = {r["team"]: i + 1 for i, r in enumerate(table)}

        def side(team):
            return {
                "team": team,
                "leaguePosition": position.get(team),
                "tableRow": by_team.get(team),
                "profileLast10": self.team_profile(div, team),
                "recentResults": self.recent_for_team(div, team, 8),
            }

        return {
            "match": {
                "div": div,
                "league": self.league_name(div),
                "date": match_date,
                "home": home,
                "away": away,
            },
            "prediction": pred,
            "home": side(home),
            "away": side(away),
            "headToHead": self.h2h(div, home, away, 8),
            "table": table,
        }
