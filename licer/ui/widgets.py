"""Small reusable pieces: team crests, logo, cards, bars, tables."""
import os
import re

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QLabel,
                               QProgressBar, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

try:
    from PySide6.QtSvg import QSvgRenderer
except Exception:  # pragma: no cover
    QSvgRenderer = None

from ..config import (ASSETS_DIR, CRESTS_DIR, DIV_FLAG, FLAGS_DIR, LEAGUE_DIR,
                      LEAGUE_MANIFEST)
from . import theme


# ---------------------------------------------------------------------------
# Crests and logo
# ---------------------------------------------------------------------------
def slug(name):
    """File name used for a team's crest: lower-case letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def initials(name):
    words = re.findall(r"[A-Za-z0-9]+", name or "")
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return (words[0][:3] if words else "?").upper()


_cache = {}

# team -> division registry, populated once from AppState (see
# register_team_divs). Lets crest_pixmap pick the right country flag for the
# fallback without threading div through every call site. Domestic leagues
# win over CL for the same club (a Champions League club's flag is its
# domestic country's anyway).
_team_div = {}


def register_team_divs(state):
    _team_div.clear()
    try:
        divs = [d for d in state.leagues() if d != "CL"] + \
               [d for d in state.leagues() if d == "CL"]
        for div in divs:
            for t in state.teams(div):
                _team_div.setdefault(t, div)
    except Exception:
        pass
    _cache.clear()


def _flag_pixmap(team, size):
    """Country flag for the team's league, or None (CL/club unknown)."""
    div = _team_div.get(team)
    code = DIV_FLAG.get(div or "")
    if not code:
        return None
    path = os.path.join(FLAGS_DIR, code + ".png")
    if not os.path.exists(path):
        return None
    try:
        pm = QPixmap(path)
        if pm.isNull():
            return None
        return pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    except Exception:
        return None


def _badge(team, size):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(theme.YELLOW))
    p.setPen(QPen(QColor("#000000"), max(2, size // 18)))
    m = size * 0.06
    p.drawEllipse(QRectF(m, m, size - 2 * m, size - 2 * m))
    f = QFont("Segoe UI")
    f.setBold(True)
    f.setPixelSize(max(8, int(size * 0.36)))
    p.setFont(f)
    p.setPen(QColor("#000000"))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, initials(team))
    p.end()
    return pm


# A saved crest bigger than this (either side, in pixels) is decoded at a
# capped size first. Without this, a multi-megapixel photo saved by mistake
# (e.g. a full page screenshot instead of a small badge) can take a
# noticeable moment to decode and scale every time it is first drawn, which
# can make the app look like it has frozen.
_MAX_SOURCE_PX = 512


def crest_pixmap(team, size=40):
    key = (team, size)
    if key in _cache:
        return _cache[key]
    pm = None
    base = slug(team)
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        path = os.path.join(CRESTS_DIR, base + ext)
        if os.path.exists(path):
            try:
                reader = QImageReader(path)
                reader.setAutoTransform(True)
                src_size = reader.size()
                if src_size.isValid() and max(src_size.width(), src_size.height()) > _MAX_SOURCE_PX:
                    # Ask the decoder itself for a small image - much faster than
                    # decoding the full-size picture and shrinking it afterwards.
                    reader.setScaledSize(src_size.scaled(_MAX_SOURCE_PX, _MAX_SOURCE_PX,
                                                         Qt.KeepAspectRatio))
                img = reader.read()
                if not img.isNull():
                    pm = QPixmap.fromImage(img).scaled(
                        size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    break
            except Exception:
                pm = None
    if pm is None:
        # Fallback chain (v1.1): real badge -> league country flag -> initials.
        pm = _flag_pixmap(team, size) or _badge(team, size)
    _cache[key] = pm
    return pm


def crest_icon(team, size=28):
    return QIcon(crest_pixmap(team, size))


def clear_crest_cache():
    _cache.clear()


def crest_label(team, size=64):
    lab = QLabel()
    lab.setPixmap(crest_pixmap(team, size))
    lab.setFixedSize(size + 6, size + 6)
    lab.setAlignment(Qt.AlignCenter)
    return lab


def match_pair_pixmap(home, away, size=22, gap=6):
    """Home crest, a small gap, away crest - side by side - for table/list rows
    that need to show both teams at once (e.g. History)."""
    w = size * 2 + gap
    pm = QPixmap(w, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.drawPixmap(0, 0, crest_pixmap(home, size))
    p.drawPixmap(size + gap, 0, crest_pixmap(away, size))
    p.end()
    return pm


def match_pair_icon(home, away, size=22):
    return QIcon(match_pair_pixmap(home, away, size))


def logo_pixmap(size=96):
    path = os.path.join(ASSETS_DIR, "logo.svg")
    if QSvgRenderer is None or not os.path.exists(path):
        return None
    renderer = QSvgRenderer(path)
    if not renderer.isValid():
        return None
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    renderer.render(p)
    p.end()
    return pm


_league_manifest = None


def _manifest():
    global _league_manifest
    if _league_manifest is None:
        try:
            import json
            with open(LEAGUE_MANIFEST, encoding="utf-8") as f:
                _league_manifest = json.load(f)
        except Exception:
            _league_manifest = {}
    return _league_manifest


def league_logo_pixmap(div, height=44):
    """Competition logo sized by height (aspect preserved), or None.

    Dark marks (measured in tools/fetch_leagues.py) get a light plate so
    they stay legible on the app's dark panels; light marks keep theirs."""
    entry = _manifest().get(div) or {}
    fname = entry.get("file")
    if not fname:
        return None
    path = os.path.join(LEAGUE_DIR, fname)
    if not os.path.exists(path):
        return None
    pm = QPixmap(path)
    if pm.isNull():
        return None
    pm = pm.scaledToHeight(height, Qt.SmoothTransformation)
    if entry.get("dark"):
        plate = QPixmap(pm.width() + 12, pm.height() + 8)
        plate.fill(Qt.transparent)
        p = QPainter(plate)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#F5F0E0"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(0, 0, plate.width(), plate.height(), 6, 6)
        p.drawPixmap(6, 4, pm)
        p.end()
        pm = plate
    return pm


def league_logo_label(div, letters, height=44):
    """Real competition logo if we have one, else the in-house roundel."""
    lab = QLabel()
    pm = league_logo_pixmap(div, height)
    if pm is not None:
        lab.setPixmap(pm)
        lab.setFixedSize(pm.width(), pm.height())
        return lab
    size = height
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


def logo_label(size=96):
    lab = QLabel()
    pm = logo_pixmap(size)
    if pm is not None:
        lab.setPixmap(pm)
        lab.setFixedSize(size, size)
    else:
        lab.setText("LiCeR")
    return lab


class ClickableFrame(QFrame):
    """A QFrame that behaves like a big button - used for the Dashboard's
    featured-match card."""
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        self.clicked.emit()
        super().mousePressEvent(event)


# ---------------------------------------------------------------------------
# Layout helpers
# ---------------------------------------------------------------------------
def card(title=None):
    frame = QFrame()
    frame.setObjectName("card")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(8)
    if title:
        t = QLabel(title)
        t.setObjectName("h2")
        lay.addWidget(t)
    return frame, lay


def label(text, name=None, wrap=False):
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    return lab


def prob_row(text, prob, fair_text=None, highlight=False):
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    name = QLabel(text)
    name.setMinimumWidth(190)
    if highlight:
        name.setStyleSheet(f"color: {theme.YELLOW}; font-weight: 800;")
    bar = QProgressBar()
    bar.setRange(0, 1000)
    bar.setValue(int(round(prob * 1000)))
    bar.setFormat(f"{prob * 100:.1f}%")
    lay.addWidget(name)
    lay.addWidget(bar, 1)
    if fair_text is not None:
        fair = QLabel(fair_text)
        fair.setObjectName("muted")
        fair.setMinimumWidth(80)
        fair.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(fair)
    return row


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def make_table(headers, stretch=None):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setShowGrid(False)
    # Tables built here are shown at their full height inside a page-level
    # QScrollArea (setWidgetResizable). Letting the table keep its own vertical
    # scrollbar creates nested QAbstractScrollAreas: on Qt 6, wheel events at
    # the bottom of the outer scroll area can drive QTableView::updateGeometries
    # and the scrollbar's queued geometry events into an infinite loop, freezing
    # the GUI at full CPU. These tables never need an inner vertical bar, so
    # turn it off and let the page scroll area own all vertical scrolling.
    t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    hdr = t.horizontalHeader()
    hdr.setStretchLastSection(True)
    if stretch is not None:
        from PySide6.QtWidgets import QHeaderView
        hdr.setSectionResizeMode(stretch, QHeaderView.Stretch)
    return t


def cell(text, align=None, bold=False, color=None):
    it = QTableWidgetItem("" if text is None else str(text))
    if align == "c":
        it.setTextAlignment(Qt.AlignCenter)
    elif align == "r":
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if bold:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    if color:
        it.setForeground(QColor(color))
    return it


def pct(p):
    return f"{p * 100:.1f}%"


def odds_text(p):
    return f"{1.0 / p:.2f}" if p and p > 0.0005 else "-"


def form_color(ch):
    return {"W": theme.GREEN, "D": theme.YELLOW, "L": theme.BAD}.get(ch, theme.MUTED)
