"""Performance page (v1.1): how the model, the AI and tracked picks did.

Everything here is computed from the frozen bet snapshots in History, so
the numbers describe the predictions as they were made - never recomputed
with today's data or today's parameters."""
import csv
import os

from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from . import theme
from .widgets import card, cell, make_table


class PerformancePage(QWidget):
    def __init__(self, state):
        super().__init__()
        self.state = state
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 8, 18, 12)
        top = QHBoxLayout()
        title = QLabel("Performance")
        title.setObjectName("h1")
        top.addWidget(title)
        top.addStretch(1)
        self.export_btn = QPushButton("Export CSV")
        self.export_btn.clicked.connect(self._export)
        top.addWidget(self.export_btn)
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setObjectName("primary")
        self.refresh_btn.clicked.connect(self.refresh)
        top.addWidget(self.refresh_btn)
        root.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(12)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)
        self.refresh()

    # ------------------------------------------------------------------
    def _clear(self):
        while self.lay.count():
            item = self.lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def refresh(self):
        self._clear()
        s = self.state.history.stats()
        if not s["total"]:
            lab = QLabel("Nothing tracked yet. On the Predictions page, use "
                         "\"Track selected\" (stake 0 is fine - tracking is free) "
                         "or \"Track AI pick\" after asking the AI. Settled picks "
                         "land here automatically once their results are in the data.")
            lab.setObjectName("muted")
            lab.setWordWrap(True)
            self.lay.addWidget(lab)
            self.lay.addStretch(1)
            return

        f, lay = card("Headline")
        clvs = [b.get("closing_odds") / b["odds"] - 1.0
                for b in self.state.history.all()
                if b.get("closing_odds") and b.get("odds")]
        avg_clv = f"{sum(clvs) / len(clvs) * 100:+.1f}%" if clvs else "-"
        lay.addWidget(QLabel(
            f"Tracked: {s['total']}  |  Settled: {s['settled']}  |  "
            f"Hit rate: {s['hit_rate']:.1f}%  |  ROI: {s['roi']:+.1f}%  |  "
            f"Avg closing-line value: {avg_clv}"))
        self.lay.addWidget(f)

        def table_card(title, headers, rows):
            f, lay = card(title)
            t = make_table(headers, stretch=0)
            for row in rows:
                rr = t.rowCount()
                t.insertRow(rr)
                for ci, val in enumerate(row):
                    t.setItem(ci and rr or rr, ci, cell(val, "r" if ci else None,
                                                        bold=(ci == 0)))
            t.setFixedHeight(t.rowCount() * 30 + 40)
            lay.addWidget(t)
            self.lay.addWidget(f)

        src_names = {"manual": "Manual / typed odds", "odds_api": "Odds API priced",
                     "model": "Model fair odds", "ai": "AI pick"}
        table_card("By source - who made the call?",
                   ["Source", "Settled", "Won", "Hit rate", "Profit", "ROI", "Avg CLV"],
                   [[src_names.get(k, k), d["n"], d["won"],
                     f"{d['hit_rate']:.1f}%", f"{d['profit']:+.2f}",
                     f"{d['roi']:+.1f}%",
                     f"{d['avg_clv']:+.1f}%" if d["avg_clv"] is not None else "-"]
                    for k, d in sorted(s["by_source"].items())])
        table_card("By league",
                   ["League", "Settled", "Won", "Hit rate", "Profit", "ROI", "Avg CLV"],
                   [[k, d["n"], d["won"], f"{d['hit_rate']:.1f}%",
                     f"{d['profit']:+.2f}", f"{d['roi']:+.1f}%",
                     f"{d['avg_clv']:+.1f}%" if d["avg_clv"] is not None else "-"]
                    for k, d in sorted(s["by_league"].items())])
        table_card("Calibration - predicted vs actually happened",
                   ["Predicted bucket", "Bets", "Avg predicted", "Observed hit rate"],
                   [[k, d["n"], f"{d['predicted']:.1f}%", f"{d['observed']:.1f}%"]
                    for k, d in s["calibration"].items()])
        note = QLabel("Calibration tells the truth about the probabilities: if the "
                     "70-80% bucket only wins 61%, both the model and any AI leaning "
                     "on it are overconfident there. Re-tune from the Model Check page "
                     "when a pattern is consistent - parameters only change when you apply them.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        self.lay.addWidget(note)
        self.lay.addStretch(1)

    # ------------------------------------------------------------------
    def _export(self):
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getSaveFileName(
            self, "Export tracked predictions", "licer-performance.csv",
            "CSV files (*.csv)")
        if not path:
            return
        bets = self.state.history.all()
        if not bets:
            return
        fields = list(bets[0].keys())
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(bets)
        self.export_btn.setText("Exported")
