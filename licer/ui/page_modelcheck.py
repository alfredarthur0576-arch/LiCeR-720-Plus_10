"""Model Check: how the model really did on past matches."""
import json
import os

from datetime import timedelta

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from ..backtest import plain_english, run_backtest
from ..config import BACKTEST_CACHE
from . import theme
from .widgets import card, cell, make_table


class _TuneThread(QThread):
    """Grid-searches model parameters on recent data (hold-out kept aside),
    exactly like tools/tune.py but without blocking the window."""
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, state):
        super().__init__()
        self.state = state

    def run(self):
        try:
            import itertools
            from ..backtest import collect, score
            s = self.state
            if not s.played:
                raise ValueError("No data loaded.")
            end = max(m.date for m in s.played)
            hold_start = end - timedelta(days=182)
            tune_start = hold_start - timedelta(days=548)
            base = dict(s.model_params())
            best = None
            for hl, k, rho in itertools.product((200, 300, 450, 700), (3, 6, 10),
                                                (-0.05, -0.1, -0.15)):
                params = dict(base, half_life=float(hl), prior_k=float(k), rho=float(rho), iters=40)
                sc = score(collect(s.by_div, tune_start, hold_start, params, 14, False))
                ll = sc["x12"]["model_logloss"] + sc["ou25"]["model_logloss"]
                if best is None or ll < best[0]:
                    best = (ll, params)
            chosen = dict(best[1], iters=60)
            hold = score(collect(s.by_div, hold_start, None, chosen, 14, False))
            cur = score(collect(s.by_div, hold_start, None, base, 14, False))
            self.done.emit({"best": chosen, "best_ll": best[0],
                            "holdout_new": hold["x12"]["model_logloss"],
                            "holdout_cur": cur["x12"]["model_logloss"],
                            "matches": hold["matches"]})
        except Exception as exc:
            self.failed.emit(str(exc))


class ModelCheckPage(QWidget):
    def __init__(self, state):
        super().__init__()
        self.state = state
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 8, 18, 12)
        top = QHBoxLayout()
        title = QLabel("Model Check")
        title.setObjectName("h1")
        top.addWidget(title)
        top.addStretch(1)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        top.addWidget(self.status)
        self.run_btn = QPushButton("Re-run the test")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self.rerun)
        top.addWidget(self.run_btn)
        root.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(12)
        self.scroll.setWidget(self.body)
        root.addWidget(self.scroll, 1)
        self.load_cached()

    # ------------------------------------------------------------------
    def load_cached(self):
        try:
            with open(BACKTEST_CACHE, "r", encoding="utf-8") as f:
                self.render(json.load(f))
        except (OSError, ValueError):
            self.render(None)

    def rerun(self):
        if not self.state.by_div:
            self.status.setText("No data loaded.")
            return
        self.run_btn.setEnabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            def progress(i, n, div):
                self.status.setText(f"Testing {div} ({i}/{n})...")
                QApplication.processEvents()
            res = run_backtest(self.state.by_div, refit_days=14, progress=progress)
            try:
                with open(BACKTEST_CACHE, "w", encoding="utf-8") as f:
                    json.dump(res, f)
            except OSError:
                pass
            self.render(res)
            self.status.setText("Test finished.")
        finally:
            QApplication.restoreOverrideCursor()
            self.run_btn.setEnabled(True)

    # ------------------------------------------------------------------
    def _clear(self):
        while self.lay.count():
            item = self.lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def render(self, res):
        self._clear()
        if not res or not res.get("matches"):
            lab = QLabel("No test results yet. Press  Re-run the test.")
            lab.setObjectName("muted")
            self.lay.addWidget(lab)
            self.lay.addStretch(1)
            return

        meta = res.get("meta", {})
        f, lay = card("What this means (plain language)")
        for line in plain_english(res):
            l = QLabel("-  " + line)
            l.setWordWrap(True)
            lay.addWidget(l)
        note = QLabel(
            "Bottom line: the model is a sensible second opinion and a good record-keeping tool. "
            "It does not beat the bookmakers' prices, so there is no guaranteed profit in it. "
            "The biggest money risk is stacking many selections into one accumulator.")
        note.setObjectName("warn")
        note.setWordWrap(True)
        lay.addWidget(note)
        stamp = QLabel(f"Test period from {meta.get('start', '?')}, leagues: "
                       f"{', '.join(meta.get('leagues', []))}, run {meta.get('made_at', '')}")
        stamp.setObjectName("muted")
        lay.addWidget(stamp)
        self.lay.addWidget(f)

        # 1X2 quality
        x = res.get("x12", {})
        if "market_logloss" in x:
            f, lay = card("Model vs bookmakers (home / draw / away)")
            t = make_table(["", "Model", "Bookmakers"], stretch=0)
            rows = [("Right pick (most likely result)", f"{x['model_accuracy'] * 100:.1f}%",
                     f"{x['market_accuracy'] * 100:.1f}%"),
                    ("Probability error (log loss, lower is better)", f"{x['model_logloss_same']:.4f}",
                     f"{x['market_logloss']:.4f}"),
                    ("Brier score (lower is better)", f"{x['model_brier']:.4f}", f"{x['market_brier']:.4f}"),
                    ("Always picking the home team", f"{x['always_home_accuracy'] * 100:.1f}%", "")]
            for i, r in enumerate(rows):
                t.insertRow(i)
                for c, v in enumerate(r):
                    t.setItem(i, c, cell(v, None if c == 0 else "c", bold=c > 0))
            t.setFixedHeight(t.rowCount() * 30 + 40)
            lay.addWidget(t)
            self.lay.addWidget(f)

        # calibration
        cal = res.get("calibration") or []
        if cal:
            f, lay = card("Is the model's confidence honest?")
            t = make_table(["When the model's favourite was rated", "Matches", "Model said", "Actually happened"],
                           stretch=0)
            for i, c in enumerate(cal):
                t.insertRow(i)
                t.setItem(i, 0, cell(c["range"]))
                t.setItem(i, 1, cell(c["n"], "c"))
                t.setItem(i, 2, cell(f"{c['predicted'] * 100:.1f}%", "c"))
                t.setItem(i, 3, cell(f"{c['actual'] * 100:.1f}%", "c", bold=True, color=theme.YELLOW))
            t.setFixedHeight(t.rowCount() * 30 + 40)
            lay.addWidget(t)
            self.lay.addWidget(f)

        # value bets
        for key, title in (("value_x12", "If you had backed every selection the model rated above Bet365's price "
                                          "(home / draw / away)"),
                           ("value_ou25", "Same test for Over / Under 2.5 goals")):
            block = res.get(key)
            if not block:
                continue
            f, lay = card(title)
            t = make_table(["Model edge at least", "Bets", "Won", "Profit (1 unit each)", "ROI"], stretch=0)
            for i, (th, v) in enumerate(sorted(block.items(), key=lambda kv: float(kv[0]))):
                t.insertRow(i)
                t.setItem(i, 0, cell(f"{float(th) * 100:.0f}%"))
                t.setItem(i, 1, cell(v["bets"], "c"))
                t.setItem(i, 2, cell(v["won"], "c"))
                t.setItem(i, 3, cell(f"{v['profit']:+.1f}", "c"))
                t.setItem(i, 4, cell(f"{v['roi']:+.1f}%", "c", bold=True,
                                     color=theme.GREEN if v["roi"] > 0 else theme.BAD))
            t.setFixedHeight(t.rowCount() * 30 + 40)
            lay.addWidget(t)
            self.lay.addWidget(f)

        # other markets
        rows = []
        for key, name in (("ou25", "Over/Under 2.5 goals"), ("btts", "Both teams to score")):
            d = res.get(key)
            if d:
                rows.append((name, d["model_logloss"], d["base_rate_logloss"]))
        if res.get("corners"):
            c = res["corners"]
            rows.append((f"Corners over {c['line']}", c["model_logloss"], c["base_rate_logloss"]))
        for c in res.get("cards", []):
            rows.append((f"Cards over {c['line']}", c["model_logloss"], c["base_rate_logloss"]))
        if rows:
            f, lay = card("Other markets vs a simple 'league average' guess (lower is better)")
            t = make_table(["Market", "Model", "Simple guess", "Verdict"], stretch=0)
            for i, (name, m, b) in enumerate(rows):
                t.insertRow(i)
                t.setItem(i, 0, cell(name))
                t.setItem(i, 1, cell(f"{m:.4f}", "c"))
                t.setItem(i, 2, cell(f"{b:.4f}", "c"))
                better = m < b
                t.setItem(i, 3, cell("Small edge over guessing" if better else "No better than guessing",
                                     "c", bold=True, color=theme.YELLOW if better else theme.BAD))
            t.setFixedHeight(t.rowCount() * 30 + 40)
            lay.addWidget(t)
            hint = QLabel("A tiny gap means the market is close to a coin-flip that the model can barely "
                          "improve on. Lower-confidence markets, so stakes should stay small.")
            hint.setObjectName("muted")
            hint.setWordWrap(True)
            lay.addWidget(hint)
            self.lay.addWidget(f)

        # ---- v1.1: re-tune (explicit apply only - never silent) ----------
        f, lay = card("Re-tune model parameters")
        cur = self.state.model_params()
        applied = self.state.settings.get("params_applied_at")
        cur_lab = QLabel(f"Active params: half-life {cur.get('half_life')}, prior_k "
                         f"{cur.get('prior_k')}, rho {cur.get('rho')} (hash {self.state.params_hash()})"
                         + (f" - applied {applied}" if applied else " - shipped defaults"))
        cur_lab.setObjectName("muted")
        cur_lab.setWordWrap(True)
        lay.addWidget(cur_lab)
        tune_row = QHBoxLayout()
        self.tune_btn = QPushButton("Re-tune on current data")
        self.tune_btn.clicked.connect(self._start_tune)
        tune_row.addWidget(self.tune_btn)
        self.tune_apply_btn = QPushButton("Apply tuned parameters")
        self.tune_apply_btn.setEnabled(False)
        self.tune_apply_btn.clicked.connect(self._apply_tune)
        tune_row.addWidget(self.tune_apply_btn)
        self.tune_reset_btn = QPushButton("Reset to shipped defaults")
        self.tune_reset_btn.clicked.connect(self._reset_tune)
        tune_row.addWidget(self.tune_reset_btn)
        tune_row.addStretch(1)
        lay.addLayout(tune_row)
        self.tune_status = QLabel("Re-tuning searches memory/prior/low-score settings on the "
                                  "last ~18 months (last 6 months held out untouched) and "
                                  "shows the winner. Nothing changes until you press Apply - "
                                  "tracked predictions keep the parameters they were made with.")
        self.tune_status.setObjectName("muted")
        self.tune_status.setWordWrap(True)
        lay.addWidget(self.tune_status)
        self._tune_result = None
        self._tune_thread = None
        self.lay.addWidget(f)
        self.lay.addStretch(1)

    # ------------------------------------------------------------------
    def _start_tune(self):
        if self._tune_thread and self._tune_thread.isRunning():
            return
        self.tune_btn.setEnabled(False)
        self.tune_status.setText("Tuning... this replays the model over the search window (can take a few minutes).")
        self._tune_thread = _TuneThread(self.state)
        self._tune_thread.done.connect(self._tune_done)
        self._tune_thread.failed.connect(
            lambda m: (self.tune_status.setText(f"Tune failed: {m}"),
                       self.tune_btn.setEnabled(True)))
        self._tune_thread.finished.connect(lambda: self.tune_btn.setEnabled(True))
        self._tune_thread.start()

    def _tune_done(self, res):
        self._tune_result = res["best"]
        b = res["best"]
        self.tune_status.setText(
            f"Best found: half-life {b['half_life']:.0f}, prior_k {b['prior_k']:.0f}, "
            f"rho {b['rho']}. Hold-out ({res['matches']} matches) 1X2 log loss: "
            f"tuned {res['holdout_new']:.4f} vs current {res['holdout_cur']:.4f} "
            f"(lower is better). Press Apply to use them from now on.")
        self.tune_apply_btn.setEnabled(True)

    def _apply_tune(self):
        if not self._tune_result:
            return
        from datetime import datetime
        self.state.set_setting("model_params", self._tune_result)
        self.state.set_setting("params_applied_at",
                               datetime.now().isoformat(timespec="seconds"))
        self.state._models.clear()
        self.tune_status.setText("Applied. New predictions use the tuned parameters; "
                                 "tracked snapshots keep their original hash.")
        self.load_cached()

    def _reset_tune(self):
        self.state.set_setting("model_params", {})
        self.state.set_setting("params_applied_at", "")
        self.state._models.clear()
        self.tune_status.setText("Reset to shipped defaults.")
        self.load_cached()
