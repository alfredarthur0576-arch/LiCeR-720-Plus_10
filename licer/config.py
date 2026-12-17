import os
import shutil
import sys
from collections import OrderedDict

APP_NAME = "LiCeR-720+"
VERSION = "1.1.6"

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
            for root, _dirs, files in os.walk(src):
                rel = os.path.relpath(root, src)
                for name in files:
                    s = os.path.join(root, name)
                    d = os.path.normpath(os.path.join(dst, rel, name))
                    if not os.path.exists(d):
                        try:
                            os.makedirs(os.path.dirname(d), exist_ok=True)
                            shutil.copy2(s, d)
                        except OSError:
                            pass
    os.makedirs(os.path.join(USER_DATA_DIR, "Logs"), exist_ok=True)
    os.makedirs(os.path.join(USER_DATA_DIR, "updates"), exist_ok=True)
    # First-run .env (keys only; the installer also seeds it). Never overwrite.
    _env_dst = os.path.join(USER_DATA_DIR, ".env")
    _env_src = os.path.join(RESOURCE_DIR, ".env.example")
    if not os.path.exists(_env_dst) and os.path.isfile(_env_src):
        try:
            shutil.copy2(_env_src, _env_dst)
        except OSError:
            pass


def load_env_files():
    """Load KEY=value pairs from USER_DATA_DIR/.env (then BASE_DIR/.env in
    source runs) into os.environ WITHOUT overriding real env vars.

    The installed app's writable home is ProgramData, so a .env dropped in
    the repo folder is invisible to it - this is the loader that fixes that.
    Settings fields still win inside the individual stored_key() helpers
    (they check the environment first, then settings)."""
    candidates = [os.path.join(USER_DATA_DIR, ".env")]
    base_env = os.path.join(BASE_DIR, ".env")
    if os.path.abspath(base_env) != os.path.abspath(candidates[0]):
        candidates.append(base_env)
    for path in candidates:
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    key, _, val = line.partition("=")
                    key, val = key.strip(), val.strip().strip('"').strip("'")
                    if key and key not in os.environ:
                        os.environ[key] = val
        except OSError:
            pass
        break  # first existing file wins


ensure_user_data()
load_env_files()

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
UPDATES_DIR = os.path.join(USER_DATA_DIR, "updates")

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
    ("G1", "Super League Greece"),
    ("DNK", "Danish Superliga"),
    ("SWZ", "Swiss Super League"),
    ("CL", "UEFA Champions League"),
    ("UEL", "UEFA Europa League"),
    ("UECL", "UEFA Conference League"),
    ("E1", "Championship (England)"),
    ("E2", "League One (England)"),
    ("E3", "League Two (England)"),
    ("SP2", "La Liga 2"),
    ("I2", "Serie B"),
    ("D2", "2. Bundesliga"),
    ("F2", "Ligue 2"),
    ("SC1", "Scottish Championship"),
    ("SC2", "Scottish League One"),
    ("SC3", "Scottish League Two"),
    # NOTE: football-data's P2.csv serves Spain's SP2 file (Div=SP2) - not
    # Portugal's second tier - so there is deliberately no P2 division.
    ("LC", "EFL Cup"),
    ("FAC", "FA Cup"),
    ("CR", "Copa del Rey"),
    ("CI", "Coppa Italia"),
    ("DFB", "DFB-Pokal"),
    ("CF", "Coupe de France"),
])
TOP5 = ["E0", "SP1", "I1", "D1", "F1"]

# Competitions that are a cup / tournament rather than a normal home-and-away
# league. The Dashboard labels their standings table differently since a
# straight points table means less in a group-plus-knockout format.
# UEL/UECL/LC/FAC/CR/CI/DFB/CF results come from ESPN backfill CSVs (no
# football-data.co.uk file exists for them); see tools/fetch_espn_competitions.py.
CUPS = {"CL", "UEL", "UECL", "LC", "FAC", "CR", "CI", "DFB", "CF"}

# Divisions with no football-data.co.uk results file: refresh_results skips
# the download for these (fixtures still refresh via ESPN) instead of
# logging a 404 per league every run.
ESPN_ONLY_DIVS = {"UEL", "UECL", "LC", "FAC", "CR", "CI", "DFB", "CF"}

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
AI_TIMEOUT = 120      # seconds per OpenRouter request (licer/ai.py default arg)
AI_MAX_TOKENS = 4000  # reasoning + answer budget. 1000 was measured to exhaust
                      # entirely on reasoning for the prediction prompt
                      # (finish_reason=length, empty content) on BOTH models;
                      # 4000 stops cleanly with the full JSON returned.
AI_DAILY_BUDGET = 20  # matches ai_daily_budget in licer_settings.json

LEAGUE_DIR = os.path.join(RESOURCE_DIR, "leagues")
LEAGUE_MANIFEST = os.path.join(LEAGUE_DIR, "manifest.json")

FIXTURES_FILE = "_upcoming_fixtures.csv"

# TheSportsDB league search names (ids are resolved at runtime from
# search_all_leagues.php - hardcoding numeric ids guessed from memory is how
# silently-wrong fixtures happen). CL has no domestic season round payload of
# the same shape; fetch_cl_fixtures.py handles it separately.
THESPORTSDB_LEAGUE_NAMES = {
    "E0": "English Premier League", "SP1": "Spanish La Liga",
    "I1": "Italian Serie A", "D1": "German Bundesliga",
    "F1": "French Ligue 1", "SC0": "Scottish Premiership",
    "T1": "Turkish Super Lig", "B1": "Belgian Pro League",
    "P1": "Portuguese Primeira Liga", "N1": "Dutch Eredivisie",
}

# Division -> country flag code (flagcdn codes; gb-eng/gb-sct are the
# constituent-country flags flagcdn serves). CL has no single country.
DIV_FLAG = {
    "E0": "gb-eng", "SP1": "es", "I1": "it", "D1": "de", "F1": "fr",
    "SC0": "gb-sct", "T1": "tr", "B1": "be", "P1": "pt", "N1": "nl",
    "G1": "gr", "DNK": "dk", "SWZ": "ch",
    # lower tiers reuse the parent country's flag
    "E1": "gb-eng", "E2": "gb-eng", "E3": "gb-eng", "SP2": "es", "I2": "it",
    "D2": "de", "F2": "fr", "SC1": "gb-sct", "SC2": "gb-sct", "SC3": "gb-sct",
    "P2": "pt",
    # domestic cups reuse the host country's flag (UEFA cups: none -> initials)
    "LC": "gb-eng", "FAC": "gb-eng", "CR": "es", "CI": "it", "DFB": "de",
    "CF": "fr",
}
FLAGS_DIR = os.path.join(CRESTS_DIR, "flags")

# Logo tooling (tools/make_web_logo.py): logo.jpeg sits in BASE_DIR,
# assets/logo.svg is the fallback; GOLD matches the theme's brand yellow.
GOLD = "#FFD400"
LOGO_DIR = BASE_DIR
LOGO_FALLBACK_DIR = ASSETS_DIR
LOGO_NAMES = ("logo.png", "logo.jpg", "logo.jpeg", "logo.webp", "logo.svg")
LOGO_CROP = (0, 0, 1, 1)  # no crop; fractions of width/height, tool's sentinel
