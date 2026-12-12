"""Lock screen: create a passkey on first run, ask for it every time after."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QDialog, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from .. import biometric
from ..security import MIN_LENGTH
from .widgets import logo_label


class LoginDialog(QDialog):
    def __init__(self, lock, parent=None):
        super().__init__(parent)
        self.lock = lock
        self.creating = not lock.has_passkey()
        self.setWindowTitle("LiCeR-720+  |  Locked")
        self.setModal(True)
        self.setFixedWidth(430)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(34, 28, 34, 28)
        lay.setSpacing(10)

        logo = logo_label(120)
        lay.addWidget(logo, 0, Qt.AlignHCenter)
        brand = QLabel("LiCeR-720+")
        brand.setObjectName("brand")
        brand.setAlignment(Qt.AlignCenter)
        lay.addWidget(brand)

        sub = QLabel("Create your passkey to lock this app." if self.creating
                     else "Enter your passkey to open.")
        sub.setObjectName("muted")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        lay.addWidget(sub)

        self.edit = QLineEdit()
        self.edit.setEchoMode(QLineEdit.Password)
        self.edit.setPlaceholderText("Passkey" if not self.creating
                                     else f"New passkey (at least {MIN_LENGTH} characters)")
        lay.addWidget(self.edit)

        self.confirm = None
        if self.creating:
            self.confirm = QLineEdit()
            self.confirm.setEchoMode(QLineEdit.Password)
            self.confirm.setPlaceholderText("Repeat passkey")
            lay.addWidget(self.confirm)

        self.msg = QLabel("")
        self.msg.setObjectName("muted")
        self.msg.setAlignment(Qt.AlignCenter)
        self.msg.setWordWrap(True)
        lay.addWidget(self.msg)

        self.btn = QPushButton("Create passkey" if self.creating else "Unlock")
        self.btn.setObjectName("primary")
        self.btn.setDefault(True)
        self.btn.clicked.connect(self.submit)
        self.edit.returnPressed.connect(self.submit)
        if self.confirm is not None:
            self.confirm.returnPressed.connect(self.submit)
        lay.addWidget(self.btn)

        self.hello_btn = None
        if not self.creating:
            try:
                hello_ok = biometric.available()
            except Exception:
                hello_ok = False
            if hello_ok:
                self.hello_btn = QPushButton("Use fingerprint / Windows Hello instead")
                self.hello_btn.clicked.connect(self._use_hello)
                lay.addWidget(self.hello_btn)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)
        self._tick()

    def _tick(self):
        if self.creating:
            return
        wait = self.lock.seconds_locked()
        self.btn.setEnabled(wait == 0)
        if wait > 0:
            self.msg.setText(f"Too many wrong tries. Try again in {wait}s.")

    def submit(self):
        text = self.edit.text()
        if self.creating:
            if len(text) < MIN_LENGTH:
                self.msg.setText(f"Passkey must be at least {MIN_LENGTH} characters.")
                return
            if text != self.confirm.text():
                self.msg.setText("The two passkeys do not match.")
                return
            self.lock.set_passkey(text)
            self.accept()
            return
        ok, message = self.lock.verify(text)
        if ok:
            self.accept()
        else:
            self.msg.setText(message)
            self.edit.clear()

    def _use_hello(self):
        wait = self.lock.seconds_locked()
        if wait > 0:
            self.msg.setText(f"Too many wrong tries. Try again in {wait}s.")
            return
        self.msg.setText("Waiting for Windows Hello...")
        QApplication.processEvents()
        try:
            ok, message = biometric.verify("Unlock LiCeR-720+")
        except Exception as exc:
            ok, message = False, f"Windows Hello failed: {exc}"
        if ok:
            self.accept()
        else:
            self.msg.setText(message)
