"""Settings: data, security and defaults."""
import os

from PySide6.QtCore import QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QScrollArea,
                               QSpinBox, QVBoxLayout, QWidget)

from ..config import APP_NAME, CRESTS_DIR, DATA_DIR, LEAGUES, VERSION
from ..live import LiveMonitor
from ..security import MIN_LENGTH
from . import theme
from .widgets import card, cell, clear_crest_cache, make_table


class _Worker(QThread):
    """Runs a (state, progress) callable off the GUI thread."""
    progress = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(self.progress.emit))
        except Exception as exc:
            self.failed.emit(str(exc))


class SettingsPage(QWidget):
    def __init__(self, state, on_reload, live_monitor=None):
        super().__init__()
        self.state = state
        self.on_reload = on_reload
        self.live = live_monitor or LiveMonitor(state)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 8, 18, 12)
        title = QLabel("Settings")
        title.setObjectName("h1")
        root.addWidget(title)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(0, 0, 6, 0)
        self.lay.setSpacing(12)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # data
        f, lay = card("Data")
        self.data_table = make_table(["League", "Code", "Matches", "Latest match", "Status"], stretch=0)
        lay.addWidget(self.data_table)
        self.data_note = QLabel("")
        self.data_note.setObjectName("muted")
        self.data_note.setWordWrap(True)
        lay.addWidget(self.data_note)
        row = QHBoxLayout()
        b = QPushButton("Reload data")
        b.setObjectName("primary")
        b.clicked.connect(self.reload)
        b2 = QPushButton("Open data folder")
        b2.clicked.connect(lambda: self._open(DATA_DIR))
        b3 = QPushButton("Open crests folder")
        b3.clicked.connect(lambda: self._open(CRESTS_DIR))
        for x in (b, b2, b3):
            row.addWidget(x)
        row.addStretch(1)
        lay.addLayout(row)
        self.lay.addWidget(f)

        # security
        f, lay = card("Security")
        idle_row = QHBoxLayout()
        idle_row.addWidget(QLabel("Lock automatically after (minutes idle, 0 = never):"))
        self.idle = QSpinBox()
        self.idle.setRange(0, 240)
        self.idle.setValue(int(state.settings.get("idle_minutes", 10)))
        self.idle.valueChanged.connect(lambda v: state.set_setting("idle_minutes", int(v)))
        idle_row.addWidget(self.idle)
        idle_row.addStretch(1)
        lay.addLayout(idle_row)
        self.old = QLineEdit()
        self.old.setEchoMode(QLineEdit.Password)
        self.old.setPlaceholderText("Current passkey")
        self.new = QLineEdit()
        self.new.setEchoMode(QLineEdit.Password)
        self.new.setPlaceholderText(f"New passkey (at least {MIN_LENGTH} characters)")
        self.new2 = QLineEdit()
        self.new2.setEchoMode(QLineEdit.Password)
        self.new2.setPlaceholderText("Repeat new passkey")
        for w in (self.old, self.new, self.new2):
            lay.addWidget(w)
        cb = QPushButton("Change passkey")
        cb.clicked.connect(self.change_passkey)
        lay.addWidget(cb)
        self.sec_note = QLabel("")
        self.sec_note.setObjectName("muted")
        self.sec_note.setWordWrap(True)
        lay.addWidget(self.sec_note)
        self.lay.addWidget(f)

        # live scores
        f, lay = card("Live Scores (optional)")
        intro = QLabel(
            "Get a free API key from  dashboard.api-football.com/register  (no card needed), "
            "paste it below, and matches in your leagues update automatically while they're "
            "being played - no CSV download, no Reload data button. The key stays on this PC "
            "and is never sent anywhere by this app except to api-sports.io to fetch scores.")
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        open_site = QPushButton("Open sign-up page")
        open_site.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl("https://dashboard.api-football.com/register")))
        lay.addWidget(open_site)

        self.live_enabled = QCheckBox("Enable live scores")
        self.live_enabled.setChecked(bool(state.settings.get("live_enabled", False)))
        self.live_enabled.toggled.connect(lambda v: state.set_setting("live_enabled", bool(v)))
        lay.addWidget(self.live_enabled)

        self.live_key = QLineEdit(state.settings.get("live_api_key", ""))
        self.live_key.setEchoMode(QLineEdit.Password)
        self.live_key.setPlaceholderText("Paste API-Football key(s) here - comma-separate for fallback")
        self.live_key.editingFinished.connect(
            lambda: state.set_setting("live_api_key", self.live_key.text().strip()))
        lay.addWidget(self.live_key)

        poll_row = QHBoxLayout()
        poll_row.addWidget(QLabel("Check for score changes every"))
        self.live_poll = QSpinBox()
        self.live_poll.setRange(1, 30)
        self.live_poll.setSuffix(" min")
        self.live_poll.setValue(int(state.settings.get("live_poll_minutes", 3)))
        self.live_poll.valueChanged.connect(lambda v: state.set_setting("live_poll_minutes", int(v)))
        poll_row.addWidget(self.live_poll)
        poll_row.addStretch(1)
        lay.addLayout(poll_row)
        quota_note = QLabel("The free plan allows about 100 requests a day. Checking every "
                            "3 minutes uses roughly 20 requests an hour while a match is live "
                            "- fine for a normal matchday. A shorter interval uses it up faster.")
        quota_note.setObjectName("muted")
        quota_note.setWordWrap(True)
        lay.addWidget(quota_note)

        test_row = QHBoxLayout()
        test_btn = QPushButton("Test connection")
        test_btn.setObjectName("primary")
        test_btn.clicked.connect(self.test_live)
        test_row.addWidget(test_btn)
        test_row.addStretch(1)
        lay.addLayout(test_row)
        self.live_note = QLabel("")
        self.live_note.setObjectName("muted")
        self.live_note.setWordWrap(True)
        lay.addWidget(self.live_note)
        self.lay.addWidget(f)

        # ---- v1.1: API keys (settings win over .env/environment per feed) --
        f, lay = card("API keys")
        key_note = QLabel("Leave a field blank to use the matching variable from "
                         ".env (ProgramData\\LiCeR-720+\\.env) or the environment. "
                         "Multiple keys per field: separate them with commas - when one "
                         "key hits its daily/monthly limit the app rotates to the next. "
                         "Keys typed here are saved in licer_settings.json on this PC only.\n"
                         "Use only keys you are entitled to use: OpenRouter and API-Sports "
                         "terms forbid creating multiple accounts to multiply free-plan "
                         "limits (and OpenRouter governs free caps globally, so extra "
                         "accounts raise nothing). Rotation is meant for your own keys - "
                         "e.g. a revoked/breached key, or paid team seats.")
        key_note.setObjectName("muted")
        key_note.setWordWrap(True)
        lay.addWidget(key_note)
        self.ai_key_field = QLineEdit(state.settings.get("ai_api_key", ""))
        self.ai_key_field.setEchoMode(QLineEdit.Password)
        self.ai_key_field.setPlaceholderText("OpenRouter key(s) - comma-separate for a fallback chain")
        self.ai_key_field.editingFinished.connect(
            lambda: state.set_setting("ai_api_key", self.ai_key_field.text().strip()))
        lay.addWidget(self.ai_key_field)
        # Model pickers (primary + fallback), editable so any OpenRouter
        # slug can be typed in. Stored as ai_model / ai_fallback_model.
        from ..config import AI_FALLBACK_MODEL, AI_MODEL, AI_MODELS

        def _model_combo(which, fallback_default):
            row = QHBoxLayout()
            row.addWidget(QLabel("Primary AI model:" if which == "ai_model" else "Fallback AI model:"))
            combo = QComboBox()
            combo.setEditable(True)
            for slug, label in AI_MODELS:
                combo.addItem(label, slug)
            cur = (state.settings.get(which) or fallback_default or "").strip()
            match = next((i for i in range(combo.count())
                          if combo.itemData(i) == cur), -1)
            if match >= 0:
                combo.setCurrentIndex(match)
            else:
                combo.setCurrentText(cur)
            def save(*_a, c=combo, k=which):
                slug = (c.currentData() or c.currentText() or "").strip()
                if slug:
                    state.set_setting(k, slug)
            combo.currentIndexChanged.connect(save)
            combo.lineEdit().editingFinished.connect(save)
            row.addWidget(combo, 1)
            lay.addLayout(row)
            return combo

        self.ai_model_combo = _model_combo("ai_model", AI_MODEL)
        self.ai_fallback_combo = _model_combo("ai_fallback_model", AI_FALLBACK_MODEL)
        self.odds_key_field = QLineEdit(state.settings.get("odds_api_key", ""))
        self.odds_key_field.setEchoMode(QLineEdit.Password)
        self.odds_key_field.setPlaceholderText("Odds API key(s) - comma-separate for fallback (free: the-odds-api.com)")
        self.odds_key_field.editingFinished.connect(
            lambda: state.set_setting("odds_api_key", self.odds_key_field.text().strip()))
        lay.addWidget(self.odds_key_field)
        budget_row = QHBoxLayout()
        budget_row.addWidget(QLabel("Odds API monthly credit budget (guard):"))
        self.odds_budget = QSpinBox()
        self.odds_budget.setRange(0, 100000)
        self.odds_budget.setValue(int(state.settings.get("odds_monthly_budget") or 500))
        self.odds_budget.valueChanged.connect(
            lambda v: state.set_setting("odds_monthly_budget", int(v)))
        budget_row.addWidget(self.odds_budget)
        budget_row.addStretch(1)
        lay.addLayout(budget_row)
        self.lay.addWidget(f)

        # ---- v1.1: refresh data / fetch crests ------------------------------
        f, lay = card("Data refresh")
        refresh_note = QLabel("Refresh downloads the latest results (football-data.co.uk), "
                              "upcoming fixtures and bookmaker odds into the data folder, "
                              "then auto-settles tracked predictions. Each stage fails "
                              "soft per league; existing files are kept on failure.")
        refresh_note.setObjectName("muted")
        refresh_note.setWordWrap(True)
        lay.addWidget(refresh_note)
        refresh_row = QHBoxLayout()
        self.refresh_btn = QPushButton("Refresh data (results + fixtures + odds)")
        self.refresh_btn.setObjectName("primary")
        self.refresh_btn.clicked.connect(self._start_refresh)
        refresh_row.addWidget(self.refresh_btn)
        self.crests_btn = QPushButton("Fetch crests")
        self.crests_btn.clicked.connect(self._start_crests)
        refresh_row.addWidget(self.crests_btn)
        refresh_row.addStretch(1)
        lay.addLayout(refresh_row)
        self.refresh_status = QLabel("")
        self.refresh_status.setObjectName("muted")
        self.refresh_status.setWordWrap(True)
        lay.addWidget(self.refresh_status)
        self._worker = None
        self.lay.addWidget(f)

        # defaults
        f, lay = card("Defaults")
        r = QHBoxLayout()
        r.addWidget(QLabel("Default stake when saving to History (0 = just track the prediction):"))
        self.stake = QDoubleSpinBox()
        self.stake.setRange(0, 1_000_000)
        self.stake.setDecimals(2)
        self.stake.setValue(float(state.settings.get("default_stake", 0.0)))
        self.stake.valueChanged.connect(lambda v: state.set_setting("default_stake", float(v)))
        r.addWidget(self.stake)
        r.addStretch(1)
        lay.addLayout(r)
        self.lay.addWidget(f)

        # ---- v1.1.1: updates ------------------------------------------------
        f, lay = card("Updates")
        upd_note = QLabel("LiCeR-720+ checks GitHub Releases for a newer version "
                          "once a day at startup (Settings -> this button checks "
                          "any time). Updates download, verify their checksum and "
                          "install in place - your data and keys are never touched. "
                          "No more downloading setup files by hand.")
        upd_note.setObjectName("muted")
        upd_note.setWordWrap(True)
        lay.addWidget(upd_note)
        upd_row = QHBoxLayout()
        self.update_btn = QPushButton("Check for updates")
        self.update_btn.setObjectName("primary")
        self.update_btn.clicked.connect(self._start_update_check)
        upd_row.addWidget(self.update_btn)
        self.auto_update_box = QCheckBox("Check automatically at startup (daily)")
        self.auto_update_box.setChecked(bool(state.settings.get("check_updates_on_start", True)))
        self.auto_update_box.toggled.connect(
            lambda v: state.set_setting("check_updates_on_start", bool(v)))
        upd_row.addWidget(self.auto_update_box)
        upd_row.addStretch(1)
        lay.addLayout(upd_row)
        self.update_status = QLabel(f"Current version: {VERSION}")
        self.update_status.setObjectName("muted")
        self.update_status.setWordWrap(True)
        lay.addWidget(self.update_status)
        self.lay.addWidget(f)

        about = QLabel(f"{APP_NAME}  v{VERSION}  |  A football analysis and record-keeping tool. "
                       "Predictions are statistical estimates, not guarantees.")
        about.setObjectName("muted")
        about.setWordWrap(True)
        self.lay.addWidget(about)
        self.lay.addStretch(1)
        self.refresh()

    # ------------------------------------------------------------------
    def _start_refresh(self):
        if self._worker and self._worker.isRunning():
            return
        from .. import refresh as refresh_mod
        self.refresh_btn.setEnabled(False)
        self.refresh_status.setText("Refreshing... (results, fixtures, odds)")
        self._worker = _Worker(lambda emit: refresh_mod.refresh_all(self.state, emit))
        self._worker.progress.connect(lambda m: self.refresh_status.setText(m))
        self._worker.done.connect(self._refresh_done)
        self._worker.failed.connect(
            lambda m: (self.refresh_status.setText(f"Refresh failed: {m}"),
                       self.refresh_btn.setEnabled(True)))
        self._worker.finished.connect(lambda: self.refresh_btn.setEnabled(True))
        self._worker.start()

    def _refresh_done(self, _result):
        self.state.reload()
        clear_crest_cache()
        self.refresh()
        self.on_reload()
        self.refresh_status.setText("Refresh complete - data reloaded, tracked predictions auto-settled where results landed.")

    def _start_crests(self):
        if self._worker and self._worker.isRunning():
            return
        def job(emit):
            from ..crest_fetch import fetch_all_crests
            from ..live import key_chain as football_keys
            got, already, missing = fetch_all_crests(
                self.state, football_keys(self.state.settings), progress=emit)
            return got, already, missing
        self.crests_btn.setEnabled(False)
        self.refresh_status.setText("Fetching crests (uses your API-Football key)...")
        self._worker = _Worker(job)
        self._worker.progress.connect(lambda m: self.refresh_status.setText(m))
        self._worker.done.connect(self._crests_done)
        self._worker.failed.connect(
            lambda m: (self.refresh_status.setText(f"Crest fetch failed: {m}"),
                       self.crests_btn.setEnabled(True)))
        self._worker.finished.connect(lambda: self.crests_btn.setEnabled(True))
        self._worker.start()

    def _crests_done(self, result):
        got, already, missing = result
        clear_crest_cache()
        self.refresh_status.setText(
            f"Crests: {got} new, {already} already present, {len(missing)} missing "
            f"(names listed in crests\\coverage_report.txt).")

    def _start_update_check(self):
        if self._worker and self._worker.isRunning():
            return
        def job(_emit):
            from .. import updater
            from datetime import datetime
            info = updater.check_for_update()
            self.state.set_setting("last_update_check",
                                   datetime.now().isoformat(timespec="seconds"))
            return info
        self.update_btn.setEnabled(False)
        self.update_status.setText("Checking for updates...")
        self._worker = _Worker(job)
        self._worker.done.connect(self._update_check_done)
        self._worker.failed.connect(
            lambda m: (self.update_status.setText(f"Update check failed: {m}"),
                       self.update_btn.setEnabled(True)))
        self._worker.finished.connect(lambda: self.update_btn.setEnabled(True))
        self._worker.start()

    def _update_check_done(self, info):
        if not info:
            self.update_status.setText(
                f"You're up to date (v{VERSION} is the latest).")
            return
        from PySide6.QtWidgets import QApplication, QMessageBox
        from .. import updater
        ans = QMessageBox.question(
            self, "Update available",
            f"LiCeR-720+ {info['version']} is available.\n\n"
            f"{(info.get('notes') or '')[:500]}\n\nDownload and install now?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if ans != QMessageBox.Yes:
            self.update_status.setText(f"Update {info['version']} available - install any time from here.")
            return
        self.update_status.setText("Downloading update (checksum verified)...")
        def job(emit):
            path = updater.download_update(
                info, progress=lambda d, t: emit(
                    f"Downloading... {d // (1024*1024)} MB" + (f" / {t // (1024*1024)} MB" if t else "")))
            updater.install_update(path)
            return path
        self._worker = _Worker(job)
        self._worker.progress.connect(lambda m: self.update_status.setText(m))
        self._worker.done.connect(self._update_installed)
        self._worker.failed.connect(
            lambda m: self.update_status.setText(f"Update failed: {m}"))
        self._worker.start()

    def _update_installed(self, _path):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        self.update_status.setText(
            "Installer launched - click Yes if asked, then LiCeR-720+ restarts itself.")
        QTimer.singleShot(1500, QApplication.instance().quit)

    def _open(self, path):
        os.makedirs(path, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def refresh(self):
        t = self.data_table
        t.setRowCount(0)
        missing = []
        for i, (div, name) in enumerate(LEAGUES.items()):
            ms = self.state.by_div.get(div, [])
            t.insertRow(i)
            t.setItem(i, 0, cell(name, bold=True))
            t.setItem(i, 1, cell(div, "c"))
            t.setItem(i, 2, cell(len(ms), "c"))
            last = max((m.date for m in ms), default=None)
            t.setItem(i, 3, cell(last.strftime("%d %b %Y") if last else "-", "c"))
            ok = bool(ms)
            t.setItem(i, 4, cell("Loaded" if ok else "No CSV found", "c", bold=True,
                                 color=theme.GREEN if ok else theme.MUTED))
            if not ok:
                missing.append(div)
        t.setFixedHeight(t.rowCount() * 30 + 40)
        msg = f"{len(self.state.files)} CSV file(s) read from the data folder."
        if missing:
            msg += ("  Missing leagues: " + ", ".join(missing) + ". Save each league's football-data.co.uk "
                    "CSV into the data folder (any file name) and press Reload data.")
        if self.state.problems:
            msg += "  Skipped: " + "; ".join(self.state.problems)
        self.data_note.setText(msg)

    def reload(self):
        self.state.reload()
        clear_crest_cache()
        self.refresh()
        self.on_reload()

    def change_passkey(self):
        a, b, c = self.old.text(), self.new.text(), self.new2.text()
        if len(b) < MIN_LENGTH:
            self.sec_note.setText(f"New passkey must be at least {MIN_LENGTH} characters.")
            return
        if b != c:
            self.sec_note.setText("The two new passkeys do not match.")
            return
        ok, msg = self.state.lock.change_passkey(a, b)
        self.sec_note.setText("Passkey changed." if ok else msg)
        if ok:
            for w in (self.old, self.new, self.new2):
                w.clear()

    def test_live(self):
        self.state.set_setting("live_api_key", self.live_key.text().strip())
        self.live_note.setText("Checking...")
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
        ok, msg = self.live.test_connection()
        self.live_note.setText(msg)
