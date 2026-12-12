"""Analysis page: how the two teams compare."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QScrollArea, QVBoxLayout,
                               QWidget)

from . import theme
from .page_dashboard import form_html
from .widgets import (card, cell, crest_icon, crest_label, form_color, make_table)


def _f(v, d=1, suffix=""):
    return "-" if v is None else f"{v:.{d}f}{suffix}"


class AnalysisPage(QWidget):
    def __init__(self, state):
        super().__init__()
        self.state = state
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 8, 18, 12)
        title = QLabel("Analysis")
        title.setObjectName("h1")
        root.addWidget(title)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(12)
        self.scroll.setWidget(self.body)
        root.addWidget(self.scroll, 1)
        self._placeholder()

    def _clear(self):
        while self.lay.count():
            item = self.lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()

    def _placeholder(self):
        self._clear()
        lab = QLabel("Pick a league and two teams above, then press  Analyse Match.")
        lab.setObjectName("muted")
        lab.setAlignment(Qt.AlignCenter)
        self.lay.addStretch(1)
        self.lay.addWidget(lab)
        self.lay.addStretch(1)

    # ------------------------------------------------------------------
    def show_analysis(self, div, home, away):
        self._clear()
        st = self.state
        ph = st.team_profile(div, home)
        pa = st.team_profile(div, away)
        model = st.model(div)
        att_h, def_h = model.strength(home)
        att_a, def_a = model.strength(away)

        # header
        f, lay = card()
        row = QHBoxLayout()
        row.addWidget(crest_label(home, 64))
        t = QLabel(f"{home}   vs   {away}")
        t.setObjectName("bigteam")
        t.setAlignment(Qt.AlignCenter)
        row.addWidget(t, 1)
        row.addWidget(crest_label(away, 64))
        lay.addLayout(row)
        sub = QLabel(st.league_name(div) + "   |   based on each team's last 10 matches in the loaded data")
        sub.setObjectName("muted")
        sub.setAlignment(Qt.AlignCenter)
        lay.addWidget(sub)
        self.lay.addWidget(f)

        # comparison table
        f, lay = card("Head to head comparison")
        t = make_table(["", home, away], stretch=0)
        t.verticalHeader().setDefaultSectionSize(32)
        t.setColumnWidth(1, 200)
        t.setColumnWidth(2, 200)
        metrics = [
            ("Form (last 5, newest last)", None, None),
            ("Record last 10 (W-D-L)", f"{ph['w']}-{ph['d']}-{ph['l']}", f"{pa['w']}-{pa['d']}-{pa['l']}"),
            ("Goals scored per game", _f(ph["gf"], 2), _f(pa["gf"], 2)),
            ("Goals conceded per game", _f(ph["ga"], 2), _f(pa["ga"], 2)),
            ("Shots per game", _f(ph["shots_for"]), _f(pa["shots_for"])),
            ("Shots on target per game", _f(ph["sot_for"]), _f(pa["sot_for"])),
            ("Shots conceded per game", _f(ph["shots_against"]), _f(pa["shots_against"])),
            ("Corners won per game", _f(ph["corners_for"]), _f(pa["corners_for"])),
            ("Corners conceded per game", _f(ph["corners_against"]), _f(pa["corners_against"])),
            ("Cards per game", _f(ph["cards"]), _f(pa["cards"])),
            ("Both teams scored", _f(ph["btts_pct"], 0, "%"), _f(pa["btts_pct"], 0, "%")),
            ("Over 2.5 goals", _f(ph["over25_pct"], 0, "%"), _f(pa["over25_pct"], 0, "%")),
            ("Clean sheets", _f(ph["clean_pct"], 0, "%"), _f(pa["clean_pct"], 0, "%")),
        ]
        if ph["xg_for"] is not None or pa["xg_for"] is not None:
            metrics += [("xG for per game", _f(ph["xg_for"], 2), _f(pa["xg_for"], 2)),
                        ("xG against per game", _f(ph["xg_against"], 2), _f(pa["xg_against"], 2))]
        metrics += [
            ("Attack rating (1.00 = league average)", f"{att_h:.2f}", f"{att_a:.2f}"),
            ("Defence rating (1.00 = average, higher = better)", f"{def_h:.2f}", f"{def_a:.2f}"),
            ("Matches in the model's data", str(model.matches_played(home)), str(model.matches_played(away))),
        ]
        for i, (name, a, b) in enumerate(metrics):
            t.insertRow(i)
            t.setItem(i, 0, cell(name))
            if name.startswith("Form"):
                for col, prof in ((1, ph), (2, pa)):
                    lab = QLabel(form_html(prof["form"]))
                    lab.setAlignment(Qt.AlignCenter)
                    t.setCellWidget(i, col, lab)
                t.setItem(i, 1, cell(""))
                t.setItem(i, 2, cell(""))
            else:
                t.setItem(i, 1, cell(a, "c", bold=True))
                t.setItem(i, 2, cell(b, "c", bold=True))
        t.setFixedHeight(t.rowCount() * 32 + 40)
        lay.addWidget(t)
        self.lay.addWidget(f)

        # recent matches
        pair = QHBoxLayout()
        for team in (home, away):
            f2, lay2 = card(f"{team} - recent matches")
            rt = make_table(["Date", "H/A", "Opponent", "Score", "Res"], stretch=2)
            rt.setIconSize(QSize(22, 22))
            rt.verticalHeader().setDefaultSectionSize(28)
            for i, r in enumerate(st.recent_for_team(div, team, 8)):
                rt.insertRow(i)
                rt.setItem(i, 0, cell(r["date"]))
                rt.setItem(i, 1, cell(r["venue"], "c"))
                opp_item = cell(r["opp"])
                opp_item.setIcon(crest_icon(r["opp"], 20))
                rt.setItem(i, 2, opp_item)
                rt.setItem(i, 3, cell(r["score"], "c", bold=True))
                rt.setItem(i, 4, cell(r["res"], "c", bold=True, color=form_color(r["res"])))
            rt.setFixedHeight(rt.rowCount() * 28 + 36)
            lay2.addWidget(rt)
            pair.addWidget(f2, 1)
        holder = QWidget()
        holder.setLayout(pair)
        self.lay.addWidget(holder)

        # head to head
        f, lay = card("Previous meetings (in the loaded data)")
        h2h = st.h2h(div, home, away, 8)
        if h2h:
            ht = make_table(["Date", "Home", "Score", "Away"], stretch=1)
            ht.setIconSize(QSize(22, 22))
            ht.verticalHeader().setDefaultSectionSize(28)
            for i, r in enumerate(h2h):
                ht.insertRow(i)
                ht.setItem(i, 0, cell(r["date"]))
                home_item = cell(r["home"])
                home_item.setIcon(crest_icon(r["home"], 20))
                ht.setItem(i, 1, home_item)
                ht.setItem(i, 2, cell(r["score"], "c", bold=True, color=theme.YELLOW))
                away_item = cell(r["away"])
                away_item.setIcon(crest_icon(r["away"], 20))
                ht.setItem(i, 3, away_item)
            ht.setFixedHeight(ht.rowCount() * 28 + 36)
            lay.addWidget(ht)
        else:
            lay.addWidget(QLabel("These two teams have not met in the loaded seasons."))
        self.lay.addWidget(f)
        self.lay.addStretch(1)
