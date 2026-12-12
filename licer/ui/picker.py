"""League / fixture / team / date selector shown above Predictions and Analysis."""
from PySide6.QtCore import QDate, QSize, Signal
from PySide6.QtWidgets import (QComboBox, QDateEdit, QFrame, QGridLayout, QLabel,
                               QPushButton)

from .widgets import crest_icon


class MatchPicker(QFrame):
    run = Signal()

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.state = state
        self._fixtures = []
        self._busy = False

        grid = QGridLayout(self)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)

        self.league = QComboBox()
        self.fixture = QComboBox()
        self.home = QComboBox()
        self.away = QComboBox()
        for c in (self.home, self.away):
            c.setIconSize(QSize(22, 22))
            c.setMinimumWidth(170)
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd MMM yyyy")
        self.go = QPushButton("Analyse Match")
        self.go.setObjectName("primary")

        grid.addWidget(QLabel("League"), 0, 0)
        grid.addWidget(QLabel("Upcoming fixture"), 0, 1)
        grid.addWidget(QLabel("Home team"), 0, 2)
        grid.addWidget(QLabel("Away team"), 0, 3)
        grid.addWidget(QLabel("Match date"), 0, 4)
        grid.addWidget(self.league, 1, 0)
        grid.addWidget(self.fixture, 1, 1)
        grid.addWidget(self.home, 1, 2)
        grid.addWidget(self.away, 1, 3)
        grid.addWidget(self.date, 1, 4)
        grid.addWidget(self.go, 1, 5)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(3, 1)

        self.refresh_leagues()
        self.league.currentIndexChanged.connect(self._league_changed)
        self.fixture.currentIndexChanged.connect(self._fixture_chosen)
        self.go.clicked.connect(self.run.emit)

    # ------------------------------------------------------------------
    def refresh_leagues(self):
        self._busy = True
        self.league.clear()
        for div in self.state.leagues():
            self.league.addItem(self.state.league_name(div), div)
        self._busy = False
        self._league_changed()

    def _league_changed(self, *_):
        if self._busy:
            return
        div = self.league.currentData()
        self._busy = True
        teams = self.state.teams(div) if div else []
        for combo in (self.home, self.away):
            combo.clear()
            for t in teams:
                combo.addItem(crest_icon(t, 22), t)
        if len(teams) > 1:
            self.away.setCurrentIndex(1)
        self._fixtures = self.state.fixtures_for(div) if div else []
        self.fixture.clear()
        if self._fixtures:
            self.fixture.addItem("Pick an upcoming fixture...", None)
            for i, f in enumerate(self._fixtures):
                self.fixture.addItem(
                    f"{f.date.strftime('%d %b')} {f.time}  {f.home} v {f.away}", i)
        else:
            self.fixture.addItem("No fixtures file loaded - pick teams by hand", None)
        self._busy = False

    def _fixture_chosen(self, *_):
        if self._busy:
            return
        idx = self.fixture.currentData()
        if idx is None:
            return
        f = self._fixtures[idx]
        self._busy = True
        self.home.setCurrentText(f.home)
        self.away.setCurrentText(f.away)
        self.date.setDate(QDate(f.date.year, f.date.month, f.date.day))
        self._busy = False

    # ------------------------------------------------------------------
    def selection(self):
        """(div, home, away, 'yyyy-mm-dd')"""
        return (self.league.currentData(), self.home.currentText(),
                self.away.currentText(), self.date.date().toString("yyyy-MM-dd"))

    def select(self, div=None, home=None, away=None, match_date=None):
        if div is not None:
            i = self.league.findData(div)
            if i >= 0 and i != self.league.currentIndex():
                self.league.setCurrentIndex(i)      # triggers refill of teams
        self._busy = True
        if home:
            self.home.setCurrentText(home)
        if away:
            self.away.setCurrentText(away)
        if match_date is not None:
            self.date.setDate(QDate(match_date.year, match_date.month, match_date.day))
        self._busy = False
