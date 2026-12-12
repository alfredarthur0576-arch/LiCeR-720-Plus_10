"""Prediction / bet history stored in a local SQLite file."""
import sqlite3
from datetime import datetime

from .markets import evaluate, result_text

STATUSES = ("Pending", "Won", "Lost", "Void")


class History:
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

    def _c(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        return c

    # ------------------------------------------------------------------
    def add(self, div, league, home, away, match_date, market_code, market,
            selection, label, model_prob, odds=None, stake=0.0):
        with self._c() as c:
            cur = c.execute("""
                INSERT INTO bets (created_at, div, league, home, away, match_date,
                                  market_code, market, selection, label,
                                  model_prob, odds, stake, status)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'Pending')""",
                (datetime.now().isoformat(timespec="seconds"), div, league, home,
                 away, match_date, market_code, market, selection, label,
                 model_prob, odds or None, float(stake or 0)))
            return cur.lastrowid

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

    def settle(self, bet_id, status, result=None):
        if status not in STATUSES:
            raise ValueError("Status must be one of " + ", ".join(STATUSES))
        b = self.get(bet_id)
        if not b:
            return
        profit = self._profit(status, b["odds"], b["stake"])
        with self._c() as c:
            c.execute("UPDATE bets SET status=?, result=?, profit=? WHERE id=?",
                      (status, result, profit, bet_id))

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
            self.settle(b["id"], outcome, result_text(m))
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
        return {
            "total": len(bets), "won": len(won), "lost": len(lost),
            "pending": len(pending), "settled": len(settled),
            "hit_rate": (len(won) / len(settled) * 100) if settled else 0.0,
            "staked": staked, "profit": profit,
            "roi": (profit / staked * 100) if staked else 0.0,
            "by_market": by_market,
        }
