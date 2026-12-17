"""Main window."""
import time

from PySide6.QtCore import QEvent, QObject, QThread, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFrame,
                               QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from ..config import APP_NAME, VERSION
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


class _UpdateCheckThread(QThread):
    checked = Signal(object)
    failed = Signal(str)

    def run(self):
        try:
            from .. import updater
            self.checked.emit(updater.check_for_update())
        except Exception as exc:
            self.failed.emit(str(exc))


class _UpdateDownloadThread(QThread):
    progress = Signal(int, int)
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, info):
        super().__init__()
        self.info = info

    def run(self):
        try:
            from .. import updater
            path = updater.download_update(
                self.info, progress=lambda d, t: self.progress.emit(d, t))
            self.done.emit(path)
        except Exception as exc:
            self.failed.emit(str(exc))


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

        # Auto-update check (v1.1.1): at most once a day, a few seconds after
        # startup so it never delays the window. Fail-soft: offline just
        # means no prompt today.
        self._update_thread = None
        self._dl_thread = None
        QTimer.singleShot(6000, self._maybe_check_update)

    def _maybe_check_update(self):
        if not self.state.settings.get("check_updates_on_start", True):
            return
        last = self.state.settings.get("last_update_check") or ""
        try:
            from datetime import datetime, timedelta
            if last and datetime.now() - datetime.fromisoformat(last) < timedelta(hours=24):
                return
            self.state.set_setting("last_update_check",
                                   datetime.now().isoformat(timespec="seconds"))
        except Exception:
            pass
        self._update_thread = _UpdateCheckThread(self)
        self._update_thread.checked.connect(self._update_available)
        self._update_thread.failed.connect(lambda _m: None)  # silent on startup
        self._update_thread.start()

    def _update_available(self, info):
        if not info:
            return
        notes = (info.get("notes") or "")[:600]
        ans = QMessageBox.question(
            self, APP_NAME + " update available",
            f"LiCeR-720+ {info['version']} is available (you have {VERSION}).\n\n"
            f"{notes}\n\nInstall it now? Your data, passkey and keys stay "
            f"exactly as they are.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ans == QMessageBox.Yes:
            self._offer_install(info)

    def _offer_install(self, info):
        from PySide6.QtWidgets import QProgressDialog
        from .. import updater
        dlg = QProgressDialog("Downloading update...", "Cancel", 0, 0, self)
        dlg.setWindowTitle(APP_NAME + " update")
        dlg.setModal(True)
        dlg.show()

        def on_prog(done, total):
            dlg.setMaximum(total if total else 0)
            dlg.setValue(done)

        def on_done(path):
            dlg.close()
            try:
                updater.install_update(path)
                QMessageBox.information(
                    self, APP_NAME,
                    "The installer is running - click Yes if asked, then "
                    "LiCeR-720+ will restart itself once the update is in.")
                QTimer.singleShot(1200, self.app.quit)
            except Exception as exc:
                QMessageBox.warning(self, APP_NAME, f"Update install failed:\n{exc}")

        def on_fail(msg):
            dlg.close()
            QMessageBox.warning(self, APP_NAME, f"Update download failed:\n{msg}")

        self._dl_thread = _UpdateDownloadThread(info, self)
        self._dl_thread.progress.connect(on_prog)
        self._dl_thread.done.connect(on_done)
        self._dl_thread.failed.connect(on_fail)
        dlg.canceled.connect(lambda: self._dl_thread.requestInterruption())
        self._dl_thread.start()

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
