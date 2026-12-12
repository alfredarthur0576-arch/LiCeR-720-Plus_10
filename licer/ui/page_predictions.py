"""Predictions page."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QDoubleSpinBox, QHBoxLayout,
                               QLabel, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from .. import reports
from ..markets import bookmaker_margin, edge, remove_margin, verdict
from . import theme
from .pdf import export_pdf
from .widgets import (card, cell, crest_label, make_table, odds_text, pct,
                      prob_row)

ROW_H = 34


def stat_box(value, caption):
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(6, 2, 6, 2)
    lay.setSpacing(0)
    v = QLabel(str(value))
    v.setObjectName("stat")
    v.setAlignment(Qt.AlignCenter)
    c = QLabel(caption)
    c.setObjectName("muted")
    c.setAlignment(Qt.AlignCenter)
    lay.addWidget(v)
    lay.addWidget(c)
    return w


class PredictionsPage(QWidget):
    historyChanged = Signal()

    def __init__(self, state):
        super().__init__()
        self.state = state
        self.pred = None
        self.match_date = ""
        self.row_map = {}
        self.spins = {}
        self.table = None

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 8, 18, 12)
        top = QHBoxLayout()
        title = QLabel("Predictions")
        title.setObjectName("h1")
        top.addWidget(title)
        top.addStretch(1)
        self.pdf_btn = QPushButton("Export PDF")
        self.pdf_btn.clicked.connect(self.export)
        self.pdf_btn.setEnabled(False)
        top.addWidget(self.pdf_btn)
        root.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 0, 6, 0)
        self.body_lay.setSpacing(12)
        self.scroll.setWidget(self.body)
        root.addWidget(self.scroll, 1)
        self._placeholder()

    # ------------------------------------------------------------------
    def _clear(self):
        while self.body_lay.count():
            item = self.body_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.row_map, self.spins, self.table = {}, {}, None

    def _placeholder(self):
        self._clear()
        lab = QLabel("Pick a league and two teams above, then press  Analyse Match.")
        lab.setObjectName("muted")
        lab.setAlignment(Qt.AlignCenter)
        self.body_lay.addStretch(1)
        self.body_lay.addWidget(lab)
        self.body_lay.addStretch(1)

    # ------------------------------------------------------------------
    def show_prediction(self, pred, match_date):
        self._clear()
        self.pred, self.match_date = pred, match_date
        self.pdf_btn.setEnabled(True)
        home, away = pred["home"], pred["away"]

        # -- header ----------------------------------------------------------
        f, lay = card()
        row = QHBoxLayout()
        row.addWidget(crest_label(home, 76))
        mid = QVBoxLayout()
        t = QLabel(f"{home}   vs   {away}")
        t.setObjectName("bigteam")
        t.setAlignment(Qt.AlignCenter)
        s = QLabel(f"{pred['league']}   |   {match_date}")
        s.setObjectName("muted")
        s.setAlignment(Qt.AlignCenter)
        mid.addWidget(t)
        mid.addWidget(s)
        row.addLayout(mid, 1)
        row.addWidget(crest_label(away, 76))
        lay.addLayout(row)

        top_score, top_p = pred["top_scores"][0]
        stats = QHBoxLayout()
        stats.addWidget(stat_box(f"{pred['lam_h']:.2f} - {pred['lam_a']:.2f}", "Expected goals"))
        stats.addWidget(stat_box(f"{top_score}  ({pct(top_p)})", "Most likely score"))
        stats.addWidget(stat_box(f"{pred['exp_corners']:.1f}", "Expected corners"))
        stats.addWidget(stat_box(f"{pred['exp_cards']:.1f}", "Expected cards"))
        stats.addWidget(stat_box(pred["confidence"], "Data confidence"))
        lay.addLayout(stats)
        if pred["confidence"] == "Low" or not (pred["known_home"] and pred["known_away"]):
            w = QLabel("One of these teams has very little match data (for example a newly promoted "
                       "side), so treat this prediction with extra caution.")
            w.setObjectName("warn")
            w.setWordWrap(True)
            lay.addWidget(w)
        self.body_lay.addWidget(f)

        # -- result bars -------------------------------------------------------
        rows = pred["rows"]
        f, lay = card("Match result")
        res = [r for r in rows if r["group"] == "Match Result"]
        best = max(res, key=lambda r: r["prob"])
        for r in res:
            lay.addWidget(prob_row(r["label"], r["prob"], f"fair {odds_text(r['prob'])}",
                                   highlight=(r is best)))
        self.market_note = QLabel("Type the odds SportyBet shows in the table below to see "
                                  "how they compare with the model and with the bookmaker's own view.")
        self.market_note.setObjectName("muted")
        self.market_note.setWordWrap(True)
        lay.addWidget(self.market_note)
        self.body_lay.addWidget(f)

        # -- best picks ------------------------------------------------------------
        f, lay = card("Highest-probability picks")
        picks = [r for r in rows if 0.65 <= r["prob"] <= 0.92 and r["group"] != "Correct Score"
                 and r["code"] != "OU0.5"]
        picks.sort(key=lambda r: -r["prob"])
        if picks:
            for r in picks[:6]:
                lay.addWidget(prob_row(r["label"], r["prob"], f"fair {odds_text(r['prob'])}"))
            note = ("High-probability picks usually come with short odds. A pick being likely does "
                    "not make it good value: compare the fair odds with what SportyBet actually pays.")
        else:
            note = "No selection reaches 65% in this match. It looks like an open game."
        n = QLabel(note)
        n.setObjectName("muted")
        n.setWordWrap(True)
        lay.addWidget(n)
        self.body_lay.addWidget(f)

        # -- scorelines ----------------------------------------------------------------
        f, lay = card("Most likely scorelines")
        for sc, p in pred["top_scores"]:
            lay.addWidget(prob_row(sc, p, f"fair {odds_text(p)}"))
        self.body_lay.addWidget(f)

        # -- all markets ---------------------------------------------------------------
        f, lay = card("All markets")
        warn = QLabel("Edge = model probability x your odds - 1. In tests on past matches, selections "
                      "the model liked still lost money on average (see Model Check). Use this as a "
                      "second opinion, not a signal.")
        warn.setObjectName("warn")
        warn.setWordWrap(True)
        lay.addWidget(warn)
        self._build_table(lay, rows)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Stake per selection:"))
        self.stake = QDoubleSpinBox()
        self.stake.setRange(0, 1_000_000)
        self.stake.setDecimals(2)
        self.stake.setValue(float(self.state.settings.get("default_stake", 0.0)))
        self.stake.setSpecialValueText("0 (just track)")
        bar.addWidget(self.stake)
        b1 = QPushButton("Add selected rows to History")
        b1.setObjectName("primary")
        b1.clicked.connect(self.add_selected)
        b2 = QPushButton("Add rows where I typed odds")
        b2.clicked.connect(self.add_with_odds)
        bar.addWidget(b1)
        bar.addWidget(b2)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        self.body_lay.addWidget(f)
        self.body_lay.addStretch(1)

    # ------------------------------------------------------------------
    def _build_table(self, lay, rows):
        t = make_table(["Pick", "Model %", "Fair odds", "SportyBet odds", "Edge", "Verdict"], stretch=0)
        t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.verticalHeader().setDefaultSectionSize(ROW_H)
        t.setColumnWidth(1, 90)
        t.setColumnWidth(2, 90)
        t.setColumnWidth(3, 130)
        t.setColumnWidth(4, 80)
        last = None
        for r in rows:
            if r["group"] != last:
                rr = t.rowCount()
                t.insertRow(rr)
                head = cell(r["group"].upper(), bold=True, color=theme.YELLOW)
                head.setBackground(QColor("#241F00"))
                head.setFlags(Qt.ItemIsEnabled)
                t.setItem(rr, 0, head)
                t.setSpan(rr, 0, 1, 6)
                last = r["group"]
            rr = t.rowCount()
            t.insertRow(rr)
            t.setItem(rr, 0, cell(r["label"]))
            t.setItem(rr, 1, cell(pct(r["prob"]), "r", bold=True))
            t.setItem(rr, 2, cell(odds_text(r["prob"]), "r"))
            spin = QDoubleSpinBox()
            spin.setRange(0.0, 1000.0)
            spin.setDecimals(2)
            spin.setSingleStep(0.05)
            spin.setSpecialValueText(" ")
            spin.valueChanged.connect(lambda v, row=rr: self._odds_changed(row))
            t.setCellWidget(rr, 3, spin)
            t.setItem(rr, 4, cell("", "r", bold=True))
            t.setItem(rr, 5, cell(""))
            self.row_map[rr] = r
            self.spins[rr] = spin
        t.setFixedHeight(t.rowCount() * ROW_H + 40)
        lay.addWidget(t)
        self.table = t

    def _odds_changed(self, row):
        r = self.row_map[row]
        v = self.spins[row].value()
        e = edge(r["prob"], v) if v > 1.0 else None
        edge_item = self.table.item(row, 4)
        verdict_item = self.table.item(row, 5)
        if e is None:
            edge_item.setText("")
            verdict_item.setText("")
        else:
            edge_item.setText(f"{e * 100:+.1f}%")
            verdict_item.setText(verdict(e))
            color = theme.GREEN if e >= 0.05 else (theme.YELLOW if e >= -0.03 else theme.BAD)
            edge_item.setForeground(QColor(color))
            verdict_item.setForeground(QColor(color))
        self._update_market_note()

    def _update_market_note(self):
        rows = [(rr, r) for rr, r in self.row_map.items() if r["code"] == "1X2"]
        odds = [self.spins[rr].value() for rr, _ in rows]
        if len(odds) != 3 or not all(o > 1.0 for o in odds):
            return
        probs = remove_margin(odds)
        margin = bookmaker_margin(odds)
        if not probs:
            return
        p = self.pred
        self.market_note.setText(
            f"Bookmaker margin on these three odds: {margin * 100:.1f}%.  "
            f"The bookmaker's own view (margin removed): {p['home']} {probs[0] * 100:.0f}%, "
            f"Draw {probs[1] * 100:.0f}%, {p['away']} {probs[2] * 100:.0f}%.  "
            f"Model: {p['p_home'] * 100:.0f}% / {p['p_draw'] * 100:.0f}% / {p['p_away'] * 100:.0f}%.  "
            "If the two disagree a lot, the bookmaker is usually the one who is right "
            "(they were sharper than the model in our tests).")

    # ------------------------------------------------------------------
    def _save(self, only_with_odds):
        if self.pred is None or self.table is None:
            return
        p = self.pred
        if only_with_odds:
            rows = [rr for rr in self.row_map if self.spins[rr].value() > 1.0]
        else:
            rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()})
        n = 0
        for rr in rows:
            r = self.row_map.get(rr)
            if r is None:
                continue
            odds = self.spins[rr].value()
            self.state.history.add(
                p["div"], p["league"], p["home"], p["away"], self.match_date,
                r["code"], r["group"], r["sel"], r["label"], r["prob"],
                odds if odds > 1.0 else None, self.stake.value())
            n += 1
        if n:
            self.status.setText(f"Added {n} selection(s) to History.")
            self.historyChanged.emit()
        else:
            self.status.setText("Nothing to add. " + (
                "Type some odds first." if only_with_odds
                else "Click one or more rows in the table first (hold Ctrl for several)."))

    def add_selected(self):
        self._save(False)

    def add_with_odds(self):
        self._save(True)

    def export(self):
        if self.pred is None:
            return
        rows = []
        for rr, r in sorted(self.row_map.items()):
            v = self.spins[rr].value()
            rows.append({"group": r["group"], "label": r["label"], "prob": r["prob"],
                         "odds": v if v > 1.0 else None})
        html = reports.match_html(self.pred, rows, self.match_date)
        name = f"{self.pred['home']}-v-{self.pred['away']}.pdf".replace(" ", "_")
        export_pdf(self, html, name)
