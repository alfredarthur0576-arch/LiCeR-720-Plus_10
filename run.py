"""Start LiCeR-720+.   python run.py        (add --selftest to check the screens build)"""
import os
import sys


def _install_error_log():
    """Write any error the app hits to licer_error.log instead of it just
    disappearing into the terminal (or seeming to freeze with no explanation).
    If something ever goes wrong, send that file's last few lines over."""
    import traceback
    from datetime import datetime
    try:
        from licer.config import ERROR_LOG_PATH as log_path
    except Exception:
        log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "licer_error.log")

    def handler(exc_type, exc, tb):
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(f"\n--- {datetime.now().isoformat(timespec='seconds')} ---\n")
                traceback.print_exception(exc_type, exc, tb, file=f)
        except OSError:
            pass
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            # A modal dialog waited on headless (offscreen/selftest) would
            # hang forever with nobody to click it - the log line above and
            # the stderr traceback below are the report there.
            if QApplication.instance() and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
                QMessageBox.warning(None, "LiCeR-720+",
                                    f"Something went wrong:\n{exc}\n\n"
                                    f"Details were saved to licer_error.log")
        except Exception:
            pass
        traceback.print_exception(exc_type, exc, tb)

    sys.excepthook = handler


def main():
    if "--check-update" in sys.argv:
        _install_error_log()
        from licer import updater
        try:
            info = updater.check_for_update(timeout=30)
        except updater.UpdateError as exc:
            print(f"UPDATE CHECK FAILED: {exc}")
            return 2
        if info:
            print(f"UPDATE AVAILABLE {info['version']}: {info['download_url']}")
            return 1
        print(f"UP TO DATE (v{updater.VERSION})")
        return 0
    selftest = "--selftest" in sys.argv
    if selftest:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _install_error_log()
    try:
        from PySide6.QtWidgets import QApplication, QDialog
    except ImportError:
        print("PySide6 is not installed. Run:  pip install PySide6")
        return 1
    from licer.appstate import AppState
    from licer.config import APP_NAME
    from licer.ui.login import LoginDialog
    from licer.ui.mainwindow import MainWindow
    from licer.ui.theme import apply_theme

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    if selftest:
        import tempfile
        d = tempfile.mkdtemp()
        state = AppState(db_path=os.path.join(d, "t.db"),
                         security_path=os.path.join(d, "s.json"),
                         settings_path=os.path.join(d, "set.json"))
    else:
        state = AppState()
    apply_theme(app, dark=bool(state.settings.get("dark_mode", True)))

    if selftest:
        win = MainWindow(state, app)
        win.show()
        div = state.leagues()[0]
        teams = state.teams(div)
        win.picker.select(div=div, home=teams[0], away=teams[1])
        for i in range(7):  # every NAV page builds (v1.1 added Performance)
            win.go(i)
            app.processEvents()
        win.go(1)
        win.run_analysis()
        app.processEvents()
        win.pred.table.selectRow(1)
        win.pred._save(False)
        win.go(3)
        app.processEvents()
        print("SELFTEST OK: all screens built and a match was analysed.")
        return 0

    dlg = LoginDialog(state.lock)
    if dlg.exec() != QDialog.Accepted:
        return 0
    win = MainWindow(state, app)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
