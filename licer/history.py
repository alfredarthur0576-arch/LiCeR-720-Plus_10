"""Prediction / bet history stored in a local SQLite file."""
import sqlite3
from datetime import datetime

from .markets import evaluate, result_text

STATUSES = ("Pending", "Won", "Lost", "Void")


class History:
    # Snapshot columns added in v1.1 (migration below): where the price came
    # from, the AI prediction it was based on (if any), the model's fair odds
    # at save time, the closing odds filled in at settle, and the data/params
    # the prediction was frozen against. Old rows get NULLs - stats() treats
    # NULL source as 'manual'.
    _EXTRA_COLS = {
        "source": "TEXT DEFAULT 'manual'",
        "ai_snapshot_id": "INTEGER",
        "fair_odds": "REAL",
        "closing_odds": "REAL",
        "data_asof": "TEXT",
        "params_hash": "TEXT",
    }

    def __init__(self, path):
        self.path = path
        with self._c() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS bets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    div TEXT,
                    league TEXT,
                    home TEXT NOT NULL,
                    away TEXT NOT NULL,
                    match_date TEXT,
                    market_code TEXT NOT NULL,
                    market TEXT NOT NULL,
                    selection TEXT NOT NULL,
                    label TEXT,
                    model_prob REAL,
                    odds REAL,
                    stake REAL DEFAULT 0,
                    status TEXT DEFAULT 'Pending',
                    result TEXT,
                    profit REAL DEFAULT 0
                )""")
            have = {r[1] for r in c.execute("PRAGMA table_info(bets)")}
            for col, decl in self._EXTRA_COLS.items():
                if col not in have:
                    c.execute(f"ALTER TABLE bets ADD COLUMN {col} {decl}")
            # Immutable AI prediction snapshots (v1.1): one row per Ask-AI,
            # never updated afterwards. Tracked bets point at the snapshot
            # they were based on, so the AI's own record can be scored.
            c.execute("""
                CREATE TABLE IF NOT EXISTS ai_predictions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    div TEXT, home TEXT NOT NULL, away TEXT NOT NULL,
                    match_date TEXT,
                    digest TEXT NOT NULL,
                    model_requested TEXT, model_used TEXT,
                    p_home REAL, p_draw REAL, p_away REAL,
                    pick TEXT, confidence REAL,
                    top_scoreline TEXT,
                    verdict TEXT, payload_json TEXT,
                    data_asof TEXT, params_hash TEXT
                )""")

    def _c(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        return c

    # ------------------------------------------------------------------
    def add(self, div, league, home, away, match_date, market_code, market,
            selection, label, model_prob, odds=None, stake=0.0, source="manual",
            ai_snapshot_id=None, fair_odds=None, data_asof=None, params_hash=None):
        with self._c() as c:
            cur = c.execute("""
                INSERT INTO bets (created_at, div, league, home, away, match_date,
                                  market_code, market, selection, label,
                                  model_prob, odds, stake, status, source,
                                  ai_snapshot_id, fair_odds, data_asof, params_hash)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'Pending',?,?,?,?,?)""",
                (datetime.now().isoformat(timespec="seconds"), div, league, home,
                 away, match_date, market_code, market, selection, label,
                 model_prob, odds or None, float(stake or 0), source or "manual",
                 ai_snapshot_id, fair_odds, data_asof, params_hash))
            return cur.lastrowid

    # -- AI prediction snapshots (immutable) --------------------------------
    def save_ai_prediction(self, div, home, away, match_date, digest,
                           model_requested, model_used, p_home, p_draw, p_away,
                           pick, confidence, top_scoreline, verdict,
                           payload_json, data_asof=None, params_hash=None):
        with self._c() as c:
            cur = c.execute("""
                INSERT INTO ai_predictions (created_at, div, home, away, match_date,
                    digest, model_requested, model_used, p_home, p_draw, p_away,
                    pick, confidence, top_scoreline, verdict, payload_json,
                    data_asof, params_hash)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (datetime.now().isoformat(timespec="seconds"), div, home, away,
                 match_date, digest, model_requested, model_used, p_home, p_draw,
                 p_away, pick, confidence, top_scoreline, verdict, payload_json,
                 data_asof, params_hash))
            return cur.lastrowid

    def ai_prediction(self, snap_id):
        with self._c() as c:
            r = c.execute("SELECT * FROM ai_predictions WHERE id=?",
                          (snap_id,)).fetchone()
            return dict(r) if r else None

    def latest_ai_prediction(self, div, home, away, match_date, digest=None):
        with self._c() as c:
            if digest:
                r = c.execute(
                    "SELECT * FROM ai_predictions WHERE div=? AND home=? AND away=?"
                    " AND match_date=? AND digest=? ORDER BY id DESC LIMIT 1",
                    (div, home, away, match_date, digest)).fetchone()
            else:
                r = c.execute(
                    "SELECT * FROM ai_predictions WHERE div=? AND home=? AND away=?"
                    " AND match_date=? ORDER BY id DESC LIMIT 1",
                    (div, home, away, match_date)).fetchone()
            return dict(r) if r else None

    def all(self, status=None):
        q = "SELECT * FROM bets"
        args = []
        if status and status != "All":
            q += " WHERE status = ?"
            args.append(status)
        q += " ORDER BY id DESC"
        with self._c() as c:
            return [dict(r) for r in c.execute(q, args)]

    def get(self, bet_id):
        with self._c() as c:
            r = c.execute("SELECT * FROM bets WHERE id = ?", (bet_id,)).fetchone()
            return dict(r) if r else None

    def delete(self, bet_id):
        with self._c() as c:
            c.execute("DELETE FROM bets WHERE id = ?", (bet_id,))

    @staticmethod
    def _profit(status, odds, stake):
        stake = stake or 0.0
        if status == "Won":
            return stake * ((odds or 1.0) - 1.0)
        if status == "Lost":
            return -stake
        return 0.0

    def settle(self, bet_id, status, result=None, closing_odds=None):
        if status not in STATUSES:
            raise ValueError("Status must be one of " + ", ".join(STATUSES))
        b = self.get(bet_id)
        if not b:
            return
        profit = self._profit(status, b["odds"], b["stake"])
        with self._c() as c:
            c.execute("UPDATE bets SET status=?, result=?, profit=?, "
                      "closing_odds=COALESCE(?, closing_odds) WHERE id=?",
                      (status, result, profit, closing_odds, bet_id))

    def auto_settle(self, played_matches):
        """Settle every pending bet whose match result is in the loaded data."""
        index = {(m.home, m.away, m.date.isoformat()): m for m in played_matches}
        done = 0
        for b in self.all("Pending"):
            m = index.get((b["home"], b["away"], b["match_date"]))
            if m is None:
                continue
            outcome = evaluate(b["market_code"], b["selection"], m)
            if outcome is None:
                continue
            # Closing-line value: the CSV's average/Bet365 price for this
            # selection, frozen now that the result (and its prices) landed.
            closing = None
            if b["market_code"] == "1X2" and b["selection"] in ("1", "X", "2"):
                closing = (m.mkt or {}).get(b["selection"]) or (m.b365 or {}).get(b["selection"])
            elif b["market_code"] == "OU2.5" and b["selection"] in ("Over", "Under"):
                k = "O2.5" if b["selection"] == "Over" else "U2.5"
                closing = (m.mkt or {}).get(k) or (m.b365 or {}).get(k)
            self.settle(b["id"], outcome, result_text(m), closing_odds=closing)
            done += 1
        return done

    # ------------------------------------------------------------------
    def stats(self):
        bets = self.all()
        won = [b for b in bets if b["status"] == "Won"]
        lost = [b for b in bets if b["status"] == "Lost"]
        pending = [b for b in bets if b["status"] == "Pending"]
        settled = won + lost
        staked = sum(b["stake"] or 0 for b in settled)
        profit = sum(b["profit"] or 0 for b in settled)
        by_market = {}
        for b in settled:
            d = by_market.setdefault(b["market"], {"n": 0, "won": 0, "profit": 0.0})
            d["n"] += 1
            d["won"] += 1 if b["status"] == "Won" else 0
            d["profit"] += b["profit"] or 0
        # v1.1: split by where the bet/pick came from, and closing-line value
        # (taken odds vs closing odds; >0 beats the close on average).
        def _split(keyfn):
            out = {}
            for b in settled:
                k = keyfn(b) or "manual"
                d = out.setdefault(k, {"n": 0, "won": 0, "profit": 0.0,
                                       "staked": 0.0, "clv": []})
                d["n"] += 1
                d["won"] += 1 if b["status"] == "Won" else 0
                d["profit"] += b["profit"] or 0
                d["staked"] += b["stake"] or 0
                if b.get("closing_odds") and b.get("odds"):
                    d["clv"].append(b["closing_odds"] / b["odds"] - 1.0)
            for d in out.values():
                d["hit_rate"] = (d["won"] / d["n"] * 100) if d["n"] else 0.0
                d["roi"] = (d["profit"] / d["staked"] * 100) if d["staked"] else 0.0
                d["avg_clv"] = (sum(d["clv"]) / len(d["clv"]) * 100) if d["clv"] else None
            return out

        by_source = _split(lambda b: b.get("source") or "manual")
        by_league = _split(lambda b: b["league"] or b["div"] or "?")
        # Calibration: predicted probability buckets vs observed hit rate,
        # over settled bets with a stored probability (model or AI picks).
        buckets = {}
        for b in settled:
            p = b.get("model_prob")
            if p is None:
                continue
            lo = min(9, int(p * 10))
            d = buckets.setdefault(lo, {"n": 0, "won": 0, "psum": 0.0})
            d["n"] += 1
            d["won"] += 1 if b["status"] == "Won" else 0
            d["psum"] += p
        calibration = {f"{lo*10}-{(lo+1)*10}%": {
            "n": d["n"], "predicted": round(d["psum"] / d["n"] * 100, 1),
            "observed": round(d["won"] / d["n"] * 100, 1)}
            for lo, d in sorted(buckets.items())}
        return {
            "total": len(bets), "won": len(won), "lost": len(lost),
            "pending": len(pending), "settled": len(settled),
            "hit_rate": (len(won) / len(settled) * 100) if settled else 0.0,
            "staked": staked, "profit": profit,
            "roi": (profit / staked * 100) if staked else 0.0,
            "by_market": by_market,
            "by_source": by_source,
            "by_league": by_league,
            "calibration": calibration,
        }
