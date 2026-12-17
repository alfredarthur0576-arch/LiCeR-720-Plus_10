"""Main window."""
import time

from PySide6.QtCore import QEvent, QObject, QThread, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFrame,
                               QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from ..config import APP_NAME
from ..live import LiveMonitor
from .login import LoginDialog
from .page_analysis import AnalysisPage
from .page_dashboard import DashboardPage
from .page_history import HistoryPage
from .page_modelcheck import ModelCheckPage
from .page_performance import PerformancePage
from .page_predictions import PredictionsPage
from .page_settings import SettingsPage
from .picker import MatchPicker
from .widgets import logo_label, logo_pixmap, register_team_divs
from . import theme

NAV = ["Dashboard", "Predictions", "Analysis", "History", "Model Check", "Performance", "Settings"]


class ActivityFilter(QObject):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.MouseMove, QEvent.MouseButtonPress,
                            QEvent.KeyPress, QEvent.Wheel):
            self.callback()
        return False


class _LivePollThread(QThread):
    """Runs LiveMonitor.poll() off the GUI thread, so a slow or stalled
    network request can never freeze the app the way local, on-thread work
    could. Errors are already caught inside poll() itself and stored on the
    monitor rather than raised, so this never needs to report failure back."""

    def __init__(self, monitor, parent=None):
        super().__init__(parent)
        self.monitor = monitor

    def run(self):
        try:
            self.monitor.poll()
        except Exception:
            pass


class MainWindow(QMainWindow):
    def __init__(self, state, app):
        super().__init__()
        self.state = state
        self.app = app
        self._last_activity = time.time()
        self.setWindowTitle(APP_NAME)
        pm = logo_pixmap(256)
        if pm is not None:
            self.setWindowIcon(QIcon(pm))
        self.resize(1380, 880)
        self.setMinimumSize(1100, 700)

        central = QWidget()
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.setCentralWidget(central)

        # sidebar
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(220)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 16, 0, 12)
        sl.setSpacing(0)
        lg = logo_label(120)
        sl.addWidget(lg, 0, Qt.AlignHCenter)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        brand.setAlignment(Qt.AlignHCenter)
        sub = QLabel("Football analysis")
        sub.setObjectName("brandsub")
        sub.setAlignment(Qt.AlignHCenter)
        sl.addWidget(brand)
        sl.addWidget(sub)
        sl.addSpacing(16)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.nav = []
        for i, name in enumerate(NAV):
            b = QPushButton(name)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=i: self.go(k))
            self.group.addButton(b)
            sl.addWidget(b)
            self.nav.append(b)
        sl.addStretch(1)
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("themeToggle")
        self.theme_btn.clicked.connect(self.toggle_theme)
        sl.addWidget(self.theme_btn)
        sl.addSpacing(6)
        lock = QPushButton("Lock now")
        lock.setObjectName("nav")
        lock.clicked.connect(self.lock_now)
        sl.addWidget(lock)
        outer.addWidget(side)

        # right side
        right = QVBoxLayout()
        right.setContentsMargins(14, 12, 14, 0)
        right.setSpacing(6)
        self.picker = MatchPicker(state)
        right.addWidget(self.picker)
        self.stack = QStackedWidget()
        self.live_monitor = LiveMonitor(state)
        self.dash = DashboardPage(state, self.live_monitor)
        self.pred = PredictionsPage(state)
        self.ana = AnalysisPage(state)
        self.hist = HistoryPage(state)
        self.model_page = ModelCheckPage(state)
        self.perf = PerformancePage(state)
        self.sett = SettingsPage(state, self._after_reload, self.live_monitor)
        register_team_divs(state)  # crest flag fallback lookup (v1.1)
        for p in (self.dash, self.pred, self.ana, self.hist, self.model_page, self.perf, self.sett):
            self.stack.addWidget(p)
        right.addWidget(self.stack, 1)
        outer.addLayout(right, 1)

        # wiring
        self.picker.run.connect(self.run_analysis)
        self.dash.openTeam.connect(self._open_team)
        self.dash.openFixture.connect(self._open_fixture)
        self.dash.openMatch.connect(self._open_match)
        self.pred.historyChanged.connect(self.hist.refresh)
        self.pred.historyChanged.connect(self.perf.refresh)

        # idle lock
        self._filter = ActivityFilter(self._touch)
        app.installEventFilter(self._filter)
        self._idle_timer = QTimer(self)
        self._idle_timer.timeout.connect(self._check_idle)
        self._idle_timer.start(15000)

        # live scores (off until enabled with a key in Settings)
        self._live_thread = None
        self._last_live_poll = 0.0
        self._live_timer = QTimer(self)
        self._live_timer.timeout.connect(self._maybe_poll_live)
        self._live_timer.start(30000)

        self._update_theme_btn()
        self.go(0)

    # ------------------------------------------------------------------
    def go(self, index):
        self.stack.setCurrentIndex(index)
        self.nav[index].setChecked(True)
        self.picker.setVisible(index in (1, 2))
        if index == 3:
            self.hist.refresh()
        if index == 5:
            self.perf.refresh()

    def run_analysis(self):
        div, home, away, match_date = self.picker.selection()
        if not div or not home or not away:
            return
        if home == away:
            QMessageBox.information(self, APP_NAME, "Pick two different teams.")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()  # let the wait cursor actually show up
        try:
            pred = self.state.predict(div, home, away)
            self.pred.show_prediction(pred, match_date)
            self.ana.show_analysis(div, home, away)
        except Exception as exc:  # show the problem instead of freezing silently
            QMessageBox.warning(self, APP_NAME, f"Could not analyse this match:\n{exc}")
        finally:
            QApplication.restoreOverrideCursor()

    def _open_team(self, div, team):
        try:
            self.picker.select(div=div, home=team)
            if self.picker.away.currentText() == team:
                teams = self.state.teams(div)
                other = next((t for t in teams if t != team), None)
                if other:
                    self.picker.select(away=other)
            self.go(2)
            self.run_analysis()
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, f"Could not open {team}:\n{exc}")

    def _open_fixture(self, fx):
        try:
            self.picker.select(div=fx.div, home=fx.home, away=fx.away, match_date=fx.date)
            self.go(1)
            self.run_analysis()
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, f"Could not open this fixture:\n{exc}")

    def _open_match(self, div, home, away, date):
        try:
            self.picker.select(div=div, home=home, away=away, match_date=date)
            self.go(1)
            self.run_analysis()
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, f"Could not open this match:\n{exc}")

    def _after_reload(self):
        self.picker.refresh_leagues()
        register_team_divs(self.state)
        self.dash.refresh()
        self.perf.refresh()

    # ------------------------------------------------------------------
    def _touch(self):
        self._last_activity = time.time()

    def _check_idle(self):
        minutes = int(self.state.settings.get("idle_minutes", 10) or 0)
        if minutes > 0 and self.isVisible() and time.time() - self._last_activity > minutes * 60:
            self.lock_now()

    def lock_now(self):
        self.hide()
        dlg = LoginDialog(self.state.lock)
        if dlg.exec() == QDialog.Accepted:
            self._touch()
            self.show()
        else:
            self.app.quit()

    # ------------------------------------------------------------------
    def _update_theme_btn(self):
        self.theme_btn.setText("\u2600  Light mode" if theme.is_dark() else "\U0001F319  Dark mode")

    def toggle_theme(self):
        theme.toggle_theme(self.app)
        self.state.set_setting("dark_mode", theme.is_dark())
        self._update_theme_btn()
        # Repaint whatever is already on screen with the new colours. Predictions
        # and Analysis redraw fully next time a match is opened; Dashboard and
        # History rebuild right away since they keep no extra state to redo it with.
        self.dash.refresh()
        self.hist.refresh()

    # ------------------------------------------------------------------
    def _maybe_poll_live(self):
        if self._live_thread is not None and self._live_thread.isRunning():
            return   # a previous check is still waiting on the network - skip this tick
        if not self.state.settings.get("live_enabled"):
            return
        from ..live import stored_key as _live_key
        if not _live_key(self.state.settings):
            return
        interval = max(1, int(self.state.settings.get("live_poll_minutes", 3))) * 60
        if time.time() - self._last_live_poll < interval:
            return
        self._last_live_poll = time.time()
        self._live_thread = _LivePollThread(self.live_monitor, self)
        self._live_thread.finished.connect(self._live_poll_done)
        self._live_thread.start()

    def _live_poll_done(self):
        self.dash.update_live()
