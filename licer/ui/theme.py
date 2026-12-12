"""Yellow accent theme, switchable between dark and light. Reading any color
as theme.YELLOW / theme.GREEN / etc. always gives the colour for whichever
mode is currently active - apply_theme()/toggle_theme() update them in place."""
from PySide6.QtGui import QColor, QPalette

_DARK = dict(
    BG="#0A0A0A", PANEL="#151515", PANEL2="#1E1E1E", BORDER="#2C2C2C",
    YELLOW="#FFD400", YELLOW_SOFT="#FFE566", WHITE="#FFFFFF", TEXT="#F5F5F5",
    MUTED="#A8A8A8", RED="#E10600", GREEN="#35C46A", BAD="#FF5A4F",
    TABLE_BG="#111111", TABLE_ALT="#161616", SIDEBAR_BG="#000000",
    NAV_CHECKED_BG="#1A1600", NAV_CHECKED_TEXT="#FFD400",
)
_LIGHT = dict(
    BG="#F5F3EC", PANEL="#FFFFFF", PANEL2="#F0EEE6", BORDER="#E0DCC9",
    YELLOW="#C99A00", YELLOW_SOFT="#E0B400", WHITE="#141414", TEXT="#1A1A1A",
    MUTED="#6B6B6B", RED="#C40500", GREEN="#1F9C52", BAD="#D93A2E",
    TABLE_BG="#FFFFFF", TABLE_ALT="#F6F4EC", SIDEBAR_BG="#FFFFFF",
    NAV_CHECKED_BG="#FFF3C4", NAV_CHECKED_TEXT="#141414",
)

_mode = {"dark": True}

# Module-level names other files read directly (theme.YELLOW, theme.GREEN, ...).
# apply_theme() overwrites these in place whenever the mode changes.
BG = PANEL = PANEL2 = BORDER = YELLOW = YELLOW_SOFT = WHITE = TEXT = MUTED = \
    RED = GREEN = BAD = ""
globals().update(_DARK)


def is_dark():
    return _mode["dark"]


def _build_stylesheet(c):
    return f"""
QMainWindow, QDialog {{ background: {c['BG']}; }}
QWidget {{ color: {c['TEXT']}; font-family: 'Segoe UI', 'Helvetica Neue', Arial, sans-serif; font-size: 13px; }}
QLabel {{ background: transparent; }}
QToolTip {{ background: {c['PANEL2']}; color: {c['TEXT']}; border: 1px solid {c['YELLOW']}; }}

QFrame#card {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 10px; }}
QFrame#sidebar {{ background: {c['SIDEBAR_BG']}; border-right: 2px solid {c['YELLOW']}; }}
QFrame#topbar {{ background: {c['PANEL']}; border-bottom: 1px solid {c['BORDER']}; }}

QLabel#h1 {{ font-size: 22px; font-weight: 800; color: {c['WHITE']}; }}
QLabel#h2 {{ font-size: 15px; font-weight: 700; color: {c['YELLOW']}; }}
QLabel#muted {{ color: {c['MUTED']}; }}
QLabel#brand {{ font-size: 21px; font-weight: 900; color: {c['RED']}; }}
QLabel#brandsub {{ color: {c['MUTED']}; font-size: 11px; }}
QLabel#bigteam {{ font-size: 18px; font-weight: 800; color: {c['WHITE']}; }}
QLabel#stat {{ font-size: 20px; font-weight: 800; color: {c['YELLOW']}; }}
QLabel#warn {{ color: {'#241F00' if False else c['TEXT']}; background: {'#241F00' if _mode['dark'] else '#FFF3C4'};
              border: 1px solid {'#5c4e00' if _mode['dark'] else '#E0B400'}; border-radius: 8px; padding: 8px; }}

QPushButton {{ background: {c['PANEL2']}; border: 1px solid {c['BORDER']}; border-radius: 8px;
              padding: 8px 14px; color: {c['TEXT']}; }}
QPushButton:hover {{ border-color: {c['YELLOW']}; }}
QPushButton:disabled {{ color: {c['MUTED']}; border-color: {c['BORDER']}; }}
QPushButton#primary {{ background: {c['YELLOW']}; color: #000000; font-weight: 800; border: none; }}
QPushButton#primary:hover {{ background: {c['YELLOW_SOFT']}; }}
QPushButton#danger {{ background: {'#2b0f0d' if _mode['dark'] else '#FBE2DF'};
                     border: 1px solid {'#7a1f1a' if _mode['dark'] else '#D93A2E'}; }}
QPushButton#nav {{ text-align: left; padding: 13px 18px; border: none; border-radius: 0;
                  background: transparent; font-size: 14px; border-left: 4px solid transparent;
                  color: {c['TEXT']}; }}
QPushButton#nav:hover {{ background: {'#141414' if _mode['dark'] else '#F0EEE6'}; }}
QPushButton#nav:checked {{ background: {c['NAV_CHECKED_BG']}; border-left: 4px solid {c['YELLOW']};
                          color: {c['NAV_CHECKED_TEXT']}; font-weight: 800; }}
QPushButton#chip {{ border-radius: 15px; padding: 6px 14px; background: {c['PANEL2']}; color: {c['TEXT']}; }}
QPushButton#chip:checked {{ background: {c['YELLOW']}; color: #000000; font-weight: 800; border: none; }}
QPushButton#themeToggle {{ border-radius: 15px; padding: 6px 14px; background: {c['PANEL2']};
                          color: {c['TEXT']}; font-weight: 700; }}

QComboBox, QLineEdit, QDoubleSpinBox, QSpinBox, QDateEdit {{
    background: {c['PANEL2']}; border: 1px solid {c['BORDER']}; border-radius: 6px;
    padding: 6px 8px; color: {c['TEXT']}; selection-background-color: {c['YELLOW']};
    selection-color: #000000; }}
QComboBox:focus, QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus {{ border-color: {c['YELLOW']}; }}
QComboBox QAbstractItemView {{ background: {c['PANEL2']}; color: {c['TEXT']};
    selection-background-color: {c['YELLOW']}; selection-color: #000000; outline: none; }}

QTableWidget {{ background: {c['TABLE_BG']}; alternate-background-color: {c['TABLE_ALT']};
               gridline-color: {c['BORDER']}; border: 1px solid {c['BORDER']}; border-radius: 6px; }}
QTableWidget::item:selected {{ background: {'#3A3200' if _mode['dark'] else '#FFF3C4'}; color: {c['YELLOW']}; }}
QHeaderView::section {{ background: {c['YELLOW']}; color: #000000; font-weight: 800;
                       padding: 6px; border: none; }}
QListWidget {{ background: {c['TABLE_BG']}; border: 1px solid {c['BORDER']}; border-radius: 6px; color: {c['TEXT']}; }}
QListWidget::item {{ padding: 6px; }}
QListWidget::item:selected {{ background: {'#3A3200' if _mode['dark'] else '#FFF3C4'}; color: {c['YELLOW']}; }}
QListWidget::item:hover {{ background: {'#1c1c1c' if _mode['dark'] else '#F0EEE6'}; }}

QTabWidget::pane {{ border: 1px solid {c['BORDER']}; border-radius: 6px; top: -1px; }}
QTabBar::tab {{ background: {c['PANEL2']}; padding: 8px 18px; border: 1px solid {c['BORDER']};
               border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px;
               color: {c['TEXT']}; }}
QTabBar::tab:selected {{ background: {c['YELLOW']}; color: #000000; font-weight: 800; }}

QProgressBar {{ background: {c['PANEL2']}; border: none; border-radius: 7px; text-align: center;
               color: #000000; font-weight: 800; min-height: 18px; max-height: 18px; }}
QProgressBar::chunk {{ background: {c['YELLOW']}; border-radius: 7px; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: {c['PANEL']}; width: 12px; }}
QScrollBar::handle:vertical {{ background: {c['BORDER']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {c['YELLOW']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: {c['PANEL']}; height: 12px; }}
QScrollBar::handle:horizontal {{ background: {c['BORDER']}; border-radius: 5px; }}
QCheckBox {{ background: transparent; }}

QFrame#featured {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 10px; }}
QFrame#featured:hover {{ border-color: {c['YELLOW']}; }}
QFrame#featureHome {{ background: #000000; border-radius: 8px; }}
QFrame#featureAway {{ background: #FFFFFF; border-radius: 8px; }}
QLabel#featureTeamDark {{ color: #FFFFFF; font-weight: 800; font-size: 15px; background: transparent; }}
QLabel#featureTeamLight {{ color: #0A0A0A; font-weight: 800; font-size: 15px; background: transparent; }}
QLabel#vsLabel {{ color: {c['YELLOW']}; font-weight: 900; font-size: 20px; }}

QFrame#newsStrip {{ background: {c['PANEL']}; border: 1px solid {c['BORDER']}; border-radius: 10px; }}
QLabel#compBadgeName {{ color: {c['MUTED']}; font-size: 10px; }}
QLabel#newsText {{ color: {c['TEXT']}; font-size: 12px; }}
QFrame#statBox {{ background: {c['PANEL2']}; border-radius: 8px; }}
"""


def apply_theme(app, dark=None):
    if dark is None:
        dark = _mode["dark"]
    _mode["dark"] = dark
    colors = _DARK if dark else _LIGHT
    globals().update(colors)
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(colors["BG"]))
    pal.setColor(QPalette.WindowText, QColor(colors["TEXT"]))
    pal.setColor(QPalette.Base, QColor(colors["TABLE_BG"]))
    pal.setColor(QPalette.AlternateBase, QColor(colors["TABLE_ALT"]))
    pal.setColor(QPalette.Text, QColor(colors["TEXT"]))
    pal.setColor(QPalette.Button, QColor(colors["PANEL2"]))
    pal.setColor(QPalette.ButtonText, QColor(colors["TEXT"]))
    pal.setColor(QPalette.Highlight, QColor(colors["YELLOW"]))
    pal.setColor(QPalette.HighlightedText, QColor("#000000"))
    pal.setColor(QPalette.ToolTipBase, QColor(colors["PANEL2"]))
    pal.setColor(QPalette.ToolTipText, QColor(colors["TEXT"]))
    app.setPalette(pal)
    app.setStyleSheet(_build_stylesheet(colors))


def toggle_theme(app):
    apply_theme(app, dark=not _mode["dark"])
