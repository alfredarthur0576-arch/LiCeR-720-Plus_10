"""Model Check: how the model really did on past matches."""
import json
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from ..backtest import plain_english, run_backtest
from ..config import BACKTEST_CACHE
from . import theme
from .widgets import card, cell, make_table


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
        self.lay.addStretch(1)
