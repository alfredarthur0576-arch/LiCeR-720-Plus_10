"""Dashboard: a featured match up top, quick stats, a small competition strip,
then leagues + a compact standings table on the right, with teams, fixtures
and results on the left."""
from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListView,
                               QListWidget, QListWidgetItem, QScrollArea,
                               QTabWidget, QVBoxLayout, QWidget)

from . import theme
from .widgets import (ClickableFrame, card, cell, crest_icon, crest_label,
                      crest_pixmap, form_color, league_logo_label, logo_label,
                      make_table, match_pair_icon)

# Small in-house badges for a few well-known competitions - not the clubs'
# or leagues' own trademarked logos, just this app's own yellow/black/white
# roundel style, so nothing here is copied from anyone else's artwork.
COMPETITIONS = [
    ("CL", "Champions League", "\u2605"),
    ("E0", "Premier League", "EPL"),
    ("SP1", "La Liga", "LL"),
    ("I1", "Serie A", "SA"),
    ("F1", "Ligue 1", "L1"),
]


def form_html(text):
    return "".join(
        f'<span style="color:{form_color(ch)}; font-weight:800;">{ch}</span> ' for ch in text)


def _stat_box(value, caption):
    box = QFrame()
    box.setObjectName("statBox")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(10, 8, 10, 8)
    lay.setSpacing(0)
    v = QLabel(str(value))
    v.setObjectName("stat")
    v.setAlignment(Qt.AlignCenter)
    c = QLabel(caption)
    c.setObjectName("muted")
    c.setAlignment(Qt.AlignCenter)
    lay.addWidget(v)
    lay.addWidget(c)
    return box


def _badge_label(code, letters, size=40):
    lab = QLabel()
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(theme.YELLOW))
    p.setPen(QPen(QColor("#000000"), 2))
    p.drawEllipse(1, 1, size - 2, size - 2)
    f = QFont("Segoe UI")
    f.setBold(True)
    f.setPixelSize(max(8, int(size * 0.30)))
    p.setFont(f)
    p.setPen(QColor("#000000"))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, letters)
    p.end()
    lab.setPixmap(pm)
    lab.setFixedSize(size, size)
    return lab


class DashboardPage(QWidget):
    openTeam = Signal(str, str)                # div, team
    openFixture = Signal(object)                # Match (unplayed fixture)
    openMatch = Signal(str, str, str, object)   # div, home, away, date or None

    def __init__(self, state, live_monitor=None):
        super().__init__()
        self.state = state
        self.live_monitor = live_monitor
        self.div = None
        self._fixtures = []
        self._live_items = []
        self._featured_match = None

        # The whole page scrolls (v1.1.1): stats, tabs and standings all get
        # their natural height instead of crush-squeezing on shorter windows.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        inner = QWidget()
        scroll.setWidget(inner)
        root = QVBoxLayout(inner)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(10)

        hero = QHBoxLayout()
        hero.addWidget(logo_label(72))
        col = QVBoxLayout()
        title = QLabel("Dashboard")
        title.setObjectName("h1")
        self.subtitle = QLabel("")
        self.subtitle.setObjectName("muted")
        col.addWidget(title)
        col.addWidget(self.subtitle)
        hero.addLayout(col, 1)
        root.addLayout(hero)

        self.live_list = QListWidget()
        self.live_list.setObjectName("card")
        self.live_list.setMaximumHeight(120)
        self.live_list.itemDoubleClicked.connect(self._live_double)
        self.live_list.setVisible(False)
        root.addWidget(self.live_list)

        # -- featured match, top -------------------------------------------------
        self.featured = ClickableFrame()
        self.featured.setObjectName("featured")
        self.featured.clicked.connect(self._featured_clicked)
        f_outer = QVBoxLayout(self.featured)
        f_outer.setContentsMargins(14, 12, 14, 12)
        f_outer.setSpacing(6)
        f_row = QHBoxLayout()
        f_row.setSpacing(14)
        self.feat_home_panel = self._make_side_panel("featureHome", "featureTeamDark")
        self.feat_away_panel = self._make_side_panel("featureAway", "featureTeamLight")
        vs = QLabel("VS")
        vs.setObjectName("vsLabel")
        vs.setAlignment(Qt.AlignCenter)
        f_row.addWidget(self.feat_home_panel["frame"], 1)
        f_row.addWidget(vs, 0)
        f_row.addWidget(self.feat_away_panel["frame"], 1)
        f_outer.addLayout(f_row)
        self.feat_sub = QLabel("")
        self.feat_sub.setObjectName("muted")
        self.feat_sub.setAlignment(Qt.AlignCenter)
        f_outer.addWidget(self.feat_sub)
        root.addWidget(self.featured)

        # -- quick stats ----------------------------------------------------------
        self.stats_row = QHBoxLayout()
        self.stats_row.setSpacing(10)
        root.addLayout(self.stats_row)

        # -- competition strip with a rotating highlight -----------------------------
        strip, strip_lay = card()
        strip.setObjectName("newsStrip")
        row = QHBoxLayout()
        row.setSpacing(16)
        for code, name, letters in COMPETITIONS:
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(league_logo_label(code, letters, 44), 0, Qt.AlignHCenter)
            lab = QLabel(name)
            lab.setObjectName("compBadgeName")
            lab.setAlignment(Qt.AlignCenter)
            col.addWidget(lab)
            row.addLayout(col)
        row.addStretch(1)
        self.news_text = QLabel("")
        self.news_text.setObjectName("newsText")
        self.news_text.setWordWrap(True)
        news_col = QVBoxLayout()
        news_title = QLabel("Highlights")
        news_title.setObjectName("h2")
        news_col.addWidget(news_title)
        news_col.addWidget(self.news_text)
        row.addLayout(news_col, 2)
        strip_lay.addLayout(row)
        root.addWidget(strip)
        self._news_items = []
        self._news_i = 0
        self._news_timer = QTimer(self)
        self._news_timer.timeout.connect(self._rotate_news)
        self._news_timer.start(8000)

        # -- main body: teams/fixtures/results (left) + leagues/table (right) --------
        body = QHBoxLayout()
        body.setSpacing(12)
        root.addLayout(body, 1)

        left = QVBoxLayout()
        self.tabs = QTabWidget()

        self.teams = QListWidget()
        self.teams.setViewMode(QListView.IconMode)
        self.teams.setIconSize(QSize(64, 64))
        self.teams.setResizeMode(QListView.Adjust)
        self.teams.setMovement(QListView.Static)
        self.teams.setGridSize(QSize(128, 112))
        self.teams.setSpacing(6)
        self.teams.setWordWrap(True)
        self.teams.setMinimumHeight(260)
        self.teams.itemDoubleClicked.connect(self._team_double)
        self.tabs.addTab(self.teams, "Teams & Crests")

        self.fixtures = QListWidget()
        self.fixtures.setMinimumHeight(260)
        self.fixtures.setIconSize(QSize(46, 20))
        self.fixtures.itemDoubleClicked.connect(self._fixture_double)
        self.tabs.addTab(self.fixtures, "Fixtures")
        self.fx_note = QLabel("")
        self.fx_note.setObjectName("muted")
        self.fx_note.setWordWrap(True)

        self.results = QListWidget()
        self.results.setMinimumHeight(260)
        self.results.setIconSize(QSize(46, 20))
        self.tabs.addTab(self.results, "Results")

        left.addWidget(self.tabs, 1)
        left.addWidget(self.fx_note)
        body.addLayout(left, 3)

        right = QVBoxLayout()
        right.setSpacing(10)
        lg_card, lg_lay = card("Leagues")
        self.league_list = QListWidget()
        self.league_list.setMaximumHeight(230)
        self.league_list.setMinimumHeight(120)
        self.league_list.currentTextChanged.connect(self._league_row_changed)
        lg_lay.addWidget(self.league_list)
        right.addWidget(lg_card)

        tb_card, tb_lay = card("Standings")
        self.table = make_table(["#", "Team", "P", "Pts", "GD", "Form"], stretch=1)
        self.table.setIconSize(QSize(22, 22))
        self.table.setMinimumHeight(220)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.table.cellDoubleClicked.connect(self._table_double)
        tb_lay.addWidget(self.table)
        right.addWidget(tb_card, 1)

        right_frame = QWidget()
        right_frame.setLayout(right)
        right_frame.setMinimumWidth(340)
        right_frame.setMaximumWidth(440)
        body.addWidget(right_frame, 2)

        self.hint = QLabel("Double-click a team to analyse it. Double-click a fixture to predict it.")
        self.hint.setObjectName("muted")
        root.addWidget(self.hint)

        self._league_names = {}
        self.refresh()

    def _make_side_panel(self, frame_name, label_name):
        frame = QFrame()
        frame.setObjectName(frame_name)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)
        crest = crest_label(" ", 56)
        crest.setAlignment(Qt.AlignCenter)
        name = QLabel("")
        name.setObjectName(label_name)
        name.setAlignment(Qt.AlignCenter)
        name.setWordWrap(True)
        lay.addWidget(crest, 0, Qt.AlignCenter)
        lay.addWidget(name)
        return {"frame": frame, "crest": crest, "name": name}

    # ------------------------------------------------------------------
    def refresh(self):
        divs = self.state.leagues()
        self._league_names = {self.state.league_name(d): d for d in divs}
        self.league_list.blockSignals(True)
        self.league_list.clear()
        for d in divs:
            self.league_list.addItem(self.state.league_name(d))
        self.league_list.blockSignals(False)

        n = len(self.state.played)
        last = self.state.last_date()
        if n:
            self.subtitle.setText(
                f"{len(divs)} leagues  |  {n:,} matches loaded  |  data up to "
                f"{last.strftime('%d %b %Y')}")
        else:
            self.subtitle.setText("No match data found. Put the CSV files in the data folder "
                                  "(Settings shows where).")
        self._fill_stats()
        if divs:
            keep = self.div if self.div in divs else divs[0]
            self.set_league(keep)

    def _league_row_changed(self, name):
        div = self._league_names.get(name)
        if div and div != self.div:
            self.set_league(div)

    def set_league(self, div):
        self.div = div
        name = self.state.league_name(div)
        if self.league_list.currentItem() is None or self.league_list.currentItem().text() != name:
            items = self.league_list.findItems(name, Qt.MatchExactly)
            if items:
                self.league_list.blockSignals(True)
                self.league_list.setCurrentItem(items[0])
                self.league_list.blockSignals(False)
        self._fill_table()
        self._fill_teams()
        self._fill_fixtures()
        self._fill_results()
        self._fill_featured()
        self._fill_news()
        self.update_live()

    # ------------------------------------------------------------------
    def _fill_stats(self):
        while self.stats_row.count():
            item = self.stats_row.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        divs = self.state.leagues()
        n_teams = len({t for d in divs for t in self.state.teams(d)})
        n_fixtures = len(self.state.fixtures)
        last = self.state.last_date()
        for value, caption in (
            (len(divs), "Leagues loaded"),
            (f"{len(self.state.played):,}", "Matches loaded"),
            (n_teams, "Teams tracked"),
            (n_fixtures, "Fixtures loaded"),
            (last.strftime("%d %b %y") if last else "-", "Data through"),
        ):
            self.stats_row.addWidget(_stat_box(value, caption))

    def _fill_table(self):
        rows = self.state.table(self.div)
        t = self.table
        t.setRowCount(0)
        for i, r in enumerate(rows, 1):
            t.insertRow(i - 1)
            t.setItem(i - 1, 0, cell(i, "c"))
            team_item = cell(r["team"], bold=True)
            team_item.setIcon(crest_icon(r["team"], 20))
            t.setItem(i - 1, 1, team_item)
            t.setItem(i - 1, 2, cell(r["p"], "c"))
            t.setItem(i - 1, 3, cell(r["pts"], "c", bold=True, color=theme.YELLOW))
            t.setItem(i - 1, 4, cell(f"{r['gd']:+d}", "c"))
            lab = QLabel(form_html(r["form"][-3:]))
            lab.setAlignment(Qt.AlignCenter)
            t.setCellWidget(i - 1, 5, lab)
        # Fixed columns sized to the capped right column (340-440px) so the
        # table never needs a horizontal scrollbar; Team/Form stretch.
        for c, w in ((0, 30), (2, 36), (3, 44), (4, 48)):
            t.setColumnWidth(c, w)
        t.setColumnWidth(5, 76)

    def _fill_teams(self):
        self.teams.clear()
        for team in self.state.teams(self.div):
            it = QListWidgetItem(crest_icon(team, 64), team)
            it.setTextAlignment(Qt.AlignHCenter)
            self.teams.addItem(it)

    def _fill_fixtures(self):
        self.fixtures.clear()
        self._fixtures = self.state.fixtures_for(self.div)[:20]
        for i, f in enumerate(self._fixtures):
            it = QListWidgetItem(f"{f.date.strftime('%a %d %b')}  {f.time}   {f.home}  v  {f.away}")
            it.setIcon(match_pair_icon(f.home, f.away, 20))
            it.setData(Qt.UserRole, i)
            self.fixtures.addItem(it)
        if self._fixtures:
            self.fx_note.setText("")
        else:
            self.fx_note.setText(
                "No upcoming fixtures loaded for this league yet. Open Settings -> "
                "\"Refresh data\" to fetch them automatically, or pick any two teams "
                "on the Predictions page.")

    def _fill_results(self):
        self.results.clear()
        for m in self.state.recent_results(self.div, 10):
            it = QListWidgetItem(
                f"{m.date.strftime('%d %b')}   {m.home}  {m.fthg}-{m.ftag}  {m.away}")
            it.setIcon(match_pair_icon(m.home, m.away, 20))
            self.results.addItem(it)

    def _fill_featured(self):
        home = away = None
        date = None
        sub = ""
        if self._fixtures:
            fx = self._fixtures[0]
            home, away, date = fx.home, fx.away, fx.date
            sub = f"Next up in {self.state.league_name(self.div)}  |  {fx.date.strftime('%a %d %b')}  {fx.time}"
        else:
            rows = self.state.table(self.div)
            if len(rows) >= 2:
                home, away = rows[0]["team"], rows[1]["team"]
                sub = f"No upcoming fixture loaded - showing the top of the {self.state.league_name(self.div)} table"
        self._featured_match = (self.div, home, away, date) if home and away else None
        if not self._featured_match:
            self.featured.setVisible(False)
            return
        self.featured.setVisible(True)
        self.feat_home_panel["crest"].setPixmap(crest_pixmap(home, 56))
        self.feat_home_panel["name"].setText(home)
        self.feat_away_panel["crest"].setPixmap(crest_pixmap(away, 56))
        self.feat_away_panel["name"].setText(away)
        self.feat_sub.setText(sub + "   -   tap to analyse")

    def _featured_clicked(self):
        if self._featured_match:
            self.openMatch.emit(*self._featured_match)

    # -- "Highlights" strip: real numbers from the loaded data, not fabricated news --
    def _fill_news(self):
        items = []
        rows = self.state.table(self.div)
        name = self.state.league_name(self.div)
        if rows:
            leader = rows[0]
            items.append(f"{name}: {leader['team']} lead the table with {leader['pts']} points "
                        f"from {leader['p']} played.")
            most_gf = max(rows, key=lambda r: r["gf"])
            items.append(f"{name}: {most_gf['team']} have scored the most goals so far ({most_gf['gf']}).")
        recent = self.state.recent_results(self.div, 1)
        if recent:
            m = recent[0]
            items.append(f"{name}: most recent result - {m.home} {m.fthg}-{m.ftag} {m.away}.")
        if not items:
            items = [f"{name}: no results loaded yet for this league."]
        self._news_items = items
        self._news_i = 0
        self.news_text.setText(self._news_items[0])

    def _rotate_news(self):
        if len(self._news_items) < 2:
            return
        self._news_i = (self._news_i + 1) % len(self._news_items)
        self.news_text.setText(self._news_items[self._news_i])

    def update_live(self):
        mon = self.live_monitor
        self._live_items = [fx for fx in (mon.live_now if mon else []) if fx["div"] == self.div]
        self.live_list.clear()
        for fx in self._live_items:
            minute = f"{fx['minute']}'" if fx.get("minute") is not None else fx.get("status", "")
            hg = fx.get("home_goals")
            ag = fx.get("away_goals")
            score = f"{hg if hg is not None else '-'} - {ag if ag is not None else '-'}"
            item = QListWidgetItem(f"\U0001F534 LIVE {minute}   {fx['home']}  {score}  {fx['away']}")
            item.setIcon(match_pair_icon(fx["home"], fx["away"], 20))
            self.live_list.addItem(item)
        self.live_list.setVisible(bool(self._live_items))

    def _live_double(self, item):
        row = self.live_list.row(item)
        if 0 <= row < len(self._live_items):
            fx = self._live_items[row]
            self.openMatch.emit(fx["div"], fx["home"], fx["away"], None)

    # ------------------------------------------------------------------
    def _table_double(self, row, _col):
        item = self.table.item(row, 1)
        if item:
            self.openTeam.emit(self.div, item.text())

    def _team_double(self, item):
        self.openTeam.emit(self.div, item.text())

    def _fixture_double(self, item):
        idx = item.data(Qt.UserRole)
        if idx is not None and 0 <= idx < len(self._fixtures):
            self.openFixture.emit(self._fixtures[idx])
