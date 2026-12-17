"""History page: every saved prediction / bet, results and profit."""
from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QVBoxLayout, QWidget)

from .. import reports
from . import theme
from .pdf import export_pdf
from .page_predictions import stat_box
from .widgets import card, cell, crest_icon, make_table, match_pair_icon


class HistoryPage(QWidget):
    def __init__(self, state):
        super().__init__()
        self.state = state
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 8, 18, 12)
        root.setSpacing(10)
        title = QLabel("History")
        title.setObjectName("h1")
        root.addWidget(title)

        self.stats_row = QHBoxLayout()
        root.addLayout(self.stats_row)

        bar = QHBoxLayout()
        self.filter = QComboBox()
        self.filter.addItems(["All", "Pending", "Won", "Lost", "Void"])
        self.filter.currentIndexChanged.connect(self.refresh)
        bar.addWidget(QLabel("Show:"))
        bar.addWidget(self.filter)
        bar.addStretch(1)
        for text, status in (("Mark Won", "Won"), ("Mark Lost", "Lost"), ("Void", "Void"),
                             ("Back to Pending", "Pending")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, s=status: self.mark(s))
            bar.addWidget(b)
        auto = QPushButton("Auto-settle from data")
        auto.setObjectName("primary")
        auto.clicked.connect(self.auto_settle)
        bar.addWidget(auto)
        dele = QPushButton("Delete")
        dele.setObjectName("danger")
        dele.clicked.connect(self.delete)
        bar.addWidget(dele)
        pdf = QPushButton("Export PDF")
        pdf.clicked.connect(self.export)
        bar.addWidget(pdf)
        root.addLayout(bar)

        self.table = make_table(["ID", "Date", "Match", "Pick", "Model %", "Odds", "Stake",
                                 "Status", "Result", "Profit"], stretch=2)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setIconSize(QSize(48, 22))
        self.table.verticalHeader().setDefaultSectionSize(32)
        for c, w in ((0, 44), (1, 90), (3, 190), (4, 80), (5, 62), (6, 62), (7, 76), (8, 150), (9, 72)):
            self.table.setColumnWidth(c, w)
        root.addWidget(self.table, 1)

        f, lay = card("By market (settled bets)")
        self.market_table = make_table(["Market", "Bets", "Won", "Hit rate", "Profit"], stretch=0)
        self.market_table.setFixedHeight(170)
        lay.addWidget(self.market_table)
        root.addWidget(f)

        self.note = QLabel("")
        self.note.setObjectName("muted")
        root.addWidget(self.note)
        self.refresh()

    # ------------------------------------------------------------------
    def _selected_ids(self):
        ids = []
        for idx in self.table.selectionModel().selectedRows():
            it = self.table.item(idx.row(), 0)
            if it:
                ids.append(int(it.text()))
        return ids

    def refresh(self, *_):
        s = self.state.history.stats()
        while self.stats_row.count():
            item = self.stats_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        for value, cap in ((s["total"], "Saved"), (s["won"], "Won"), (s["lost"], "Lost"),
                           (s["pending"], "Pending"), (f"{s['hit_rate']:.1f}%", "Hit rate"),
                           (f"{s['staked']:.2f}", "Staked"), (f"{s['profit']:+.2f}", "Profit"),
                           (f"{s['roi']:+.1f}%", "ROI")):
            self.stats_row.addWidget(stat_box(value, cap))

        bets = self.state.history.all(self.filter.currentText())
        t = self.table
        t.setRowCount(0)
        for i, b in enumerate(bets):
            t.insertRow(i)
            t.setItem(i, 0, cell(b["id"], "c"))
            t.setItem(i, 1, cell(b["match_date"] or ""))
            match_item = cell(f"{b['home']} v {b['away']}")
            match_item.setIcon(match_pair_icon(b["home"], b["away"], 22))
            t.setItem(i, 2, match_item)
            t.setItem(i, 3, cell(b["label"] or b["selection"]))
            t.setItem(i, 4, cell(f"{(b['model_prob'] or 0) * 100:.0f}%", "c"))
            t.setItem(i, 5, cell(f"{b['odds']:.2f}" if b["odds"] else "", "c"))
            t.setItem(i, 6, cell(f"{b['stake']:.2f}" if b["stake"] else "", "c"))
            color = {"Won": theme.GREEN, "Lost": theme.BAD}.get(b["status"], theme.YELLOW)
            t.setItem(i, 7, cell(b["status"], "c", bold=True, color=color))
            t.setItem(i, 8, cell(b["result"] or ""))
            settled = b["status"] in ("Won", "Lost")
            t.setItem(i, 9, cell(f"{b['profit']:+.2f}" if settled else "", "c", bold=True,
                                 color=(theme.GREEN if (b["profit"] or 0) > 0 else theme.BAD) if settled else None))

        mt = self.market_table
        mt.setRowCount(0)
        for i, (name, d) in enumerate(sorted(s["by_market"].items())):
            mt.insertRow(i)
            mt.setItem(i, 0, cell(name))
            mt.setItem(i, 1, cell(d["n"], "c"))
            mt.setItem(i, 2, cell(d["won"], "c"))
            mt.setItem(i, 3, cell(f"{d['won'] / d['n'] * 100:.0f}%", "c"))
            mt.setItem(i, 4, cell(f"{d['profit']:+.2f}", "c", bold=True))

    # ------------------------------------------------------------------
    def mark(self, status):
        ids = self._selected_ids()
        if not ids:
            self.note.setText("Click one or more rows first.")
            return
        for i in ids:
            self.state.history.settle(i, status, "Manual" if status != "Pending" else None)
        self.note.setText(f"Marked {len(ids)} as {status}.")
        self.refresh()

    def auto_settle(self):
        n = self.state.history.auto_settle(self.state.played)
        self.note.setText(
            f"Settled {n} pending bet(s) using the results in your data files. "
            "Add newer CSV files to the data folder (then Settings > Reload) to settle more."
            if n else "Nothing to settle: no pending bet matches a finished game in the loaded data yet.")
        self.refresh()

    def delete(self):
        ids = self._selected_ids()
        if not ids:
            self.note.setText("Click one or more rows first.")
            return
        if QMessageBox.question(self, "Delete", f"Delete {len(ids)} entry(ies)? This cannot be undone.") \
                != QMessageBox.Yes:
            return
        for i in ids:
            self.state.history.delete(i)
        self.refresh()

    def export(self):
        bets = self.state.history.all(self.filter.currentText())
        html = reports.history_html(bets, self.state.history.stats())
        export_pdf(self, html, "LiCeR-720-history.pdf")
