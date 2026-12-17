import os
import shutil
import sys
from collections import OrderedDict

APP_NAME = "LiCeR-720+"
VERSION = "1.0"

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- Read-only bundled resources vs writable user data ------------------------
# Source runs keep the historical layout: everything lives beside the code in
# BASE_DIR, so DATA_DIR/CRESTS_DIR/DB_PATH/... are exactly where they always
# were. The frozen (PyInstaller) build installs read-only under Program Files,
# where nothing may be written, so resources (data/, crests/, assets/) come
# from the bundle and every writable file goes to
# %ProgramData%\LiCeR-720+ (override with LICER_DATA_DIR). The installer seeds
# that folder with onlyifdoesntexist copies; `ensure_user_data()` below does
# the same copy for any file the user does not have yet, so upgrades never
# overwrite a user's newer CSVs, crests, DB or settings.
_FROZEN = bool(getattr(sys, "frozen", False) or hasattr(sys, "_MEIPASS"))
RESOURCE_DIR = getattr(sys, "_MEIPASS", None) or BASE_DIR
if _FROZEN and not os.path.isdir(os.path.join(RESOURCE_DIR, "data")):
    _exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    if os.path.isdir(os.path.join(_exe_dir, "data")):
        RESOURCE_DIR = _exe_dir

_env_data = os.environ.get("LICER_DATA_DIR", "").strip()
if _env_data:
    USER_DATA_DIR = os.path.abspath(_env_data)
elif _FROZEN:
    _pd = os.environ.get("ProgramData", r"C:\ProgramData")
    USER_DATA_DIR = os.path.join(_pd, "LiCeR-720+")
else:
    USER_DATA_DIR = BASE_DIR


def ensure_user_data():
    """Create the writable data dir and seed any missing bundled files.

    Copies (never overwrites): data/*.csv and crests/* from RESOURCE_DIR into
    USER_DATA_DIR on first run. No-op when USER_DATA_DIR is BASE_DIR (source).
    """
    if os.path.abspath(USER_DATA_DIR) == os.path.abspath(BASE_DIR):
        return
    for sub in ("data", "crests"):
        src = os.path.join(RESOURCE_DIR, sub)
        dst = os.path.join(USER_DATA_DIR, sub)
        os.makedirs(dst, exist_ok=True)
        if os.path.isdir(src):
            for name in os.listdir(src):
                s, d = os.path.join(src, name), os.path.join(dst, name)
                if os.path.isfile(s) and not os.path.exists(d):
                    try:
                        shutil.copy2(s, d)
                    except OSError:
                        pass
    os.makedirs(os.path.join(USER_DATA_DIR, "Logs"), exist_ok=True)


ensure_user_data()

DATA_DIR = os.path.join(USER_DATA_DIR, "data")
CRESTS_DIR = os.path.join(USER_DATA_DIR, "crests")
ASSETS_DIR = os.path.join(RESOURCE_DIR, "assets")
RESOURCE_DATA_DIR = os.path.join(RESOURCE_DIR, "data")
RESOURCE_CRESTS_DIR = os.path.join(RESOURCE_DIR, "crests")
DB_PATH = os.path.join(USER_DATA_DIR, "licer_data.db")
SECURITY_PATH = os.path.join(USER_DATA_DIR, "licer_security.json")
SETTINGS_PATH = os.path.join(USER_DATA_DIR, "licer_settings.json")
BACKTEST_CACHE = os.path.join(USER_DATA_DIR, "backtest_cache.json")
ERROR_LOG_PATH = os.path.join(USER_DATA_DIR, "licer_error.log")

# football-data.co.uk division code -> display name.
# Top five first. Drop a CSV for any of the others into the data folder
# and that league appears in the app automatically.
LEAGUES = OrderedDict([
    ("E0", "Premier League"),
    ("SP1", "La Liga"),
    ("I1", "Serie A"),
    ("D1", "Bundesliga"),
    ("F1", "Ligue 1"),
    ("SC0", "Scottish Premiership"),
    ("T1", "Turkish Super Lig"),
    ("B1", "Belgian Pro League"),
    ("P1", "Portuguese Primeira Liga"),
    ("N1", "Dutch Eredivisie"),
    ("CL", "UEFA Champions League"),
])
TOP5 = ["E0", "SP1", "I1", "D1", "F1"]

# Competitions that are a cup / tournament rather than a normal home-and-away
# league. The Dashboard labels their standings table differently since a
# straight points table means less in a group-plus-knockout format.
CUPS = {"CL"}

# File the app itself writes to (not something you create by hand) when a
# live match result comes in through the Live Scores feature. It uses the
# exact same column layout as a football-data.co.uk file, so it is picked up
# by the normal data loader like any other CSV in the data folder.
LIVE_RESULTS_FILE = "_live_results.csv"

# Model settings (chosen with tools/tune.py on past data)
MODEL_PARAMS = dict(half_life=200.0, prior_k=6.0, rho=-0.10, iters=60,
                    shrink_totals=0.55, shrink_corners=0.5, shrink_cards=0.8)

# --- Restored constants -------------------------------------------------
# The shipped config.py ended at MODEL_PARAMS, but the rest of the codebase
# (licer/ai.py, server/app.py, tools/) imports the names below, so the app
# crashed on startup with ImportError. Values are taken from the evidence in
# the repo: licer_settings.json (model names, daily budget), the leagues/
# folder (league images + manifest.json), data/_upcoming_fixtures.csv
# (fixtures file written by tools/fetch_fixtures.py) and ui/theme.py (brand
# yellow). Originals were not present in any shipped zip/folder copy.

AI_CACHE = os.path.join(USER_DATA_DIR, "ai_cache.json")
AI_MODEL = "nvidia/nemotron-3.5-super-vl:free"
AI_FALLBACK_MODEL = "meta/muse-ember-1.1:free"
AI_MODELS = [
    (AI_MODEL, "Nemotron 3.5 Super VL (free)"),
    (AI_FALLBACK_MODEL, "Muse Ember 1.1 (free)"),
    ("openai/gpt-oss-20b", "GPT-OSS 20B (OpenAI)"),
]
AI_TIMEOUT = 60       # seconds per OpenRouter request (licer/ai.py default arg)
AI_MAX_TOKENS = 1000  # shared reasoning + answer budget (licer/ai.py _post_once)
AI_DAILY_BUDGET = 20  # matches ai_daily_budget in licer_settings.json

LEAGUE_DIR = os.path.join(RESOURCE_DIR, "leagues")
LEAGUE_MANIFEST = os.path.join(LEAGUE_DIR, "manifest.json")

FIXTURES_FILE = "_upcoming_fixtures.csv"

# Logo tooling (tools/make_web_logo.py): logo.jpeg sits in BASE_DIR,
# assets/logo.svg is the fallback; GOLD matches the theme's brand yellow.
GOLD = "#FFD400"
LOGO_DIR = BASE_DIR
LOGO_FALLBACK_DIR = ASSETS_DIR
LOGO_NAMES = ("logo.png", "logo.jpg", "logo.jpeg", "logo.webp", "logo.svg")
LOGO_CROP = (0, 0, 1, 1)  # no crop; fractions of width/height, tool's sentinel
