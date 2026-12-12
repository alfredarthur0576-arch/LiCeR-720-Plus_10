import os
from collections import OrderedDict

APP_NAME = "LiCeR-720+"
VERSION = "1.0"

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
CRESTS_DIR = os.path.join(BASE_DIR, "crests")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
DB_PATH = os.path.join(BASE_DIR, "licer_data.db")
SECURITY_PATH = os.path.join(BASE_DIR, "licer_security.json")
SETTINGS_PATH = os.path.join(BASE_DIR, "licer_settings.json")
BACKTEST_CACHE = os.path.join(BASE_DIR, "backtest_cache.json")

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

AI_CACHE = os.path.join(BASE_DIR, "ai_cache.json")
AI_MODEL = "openai/gpt-oss-20b"
AI_FALLBACK_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
AI_MODELS = [
    (AI_MODEL, "GPT-OSS 20B (OpenAI)"),
    (AI_FALLBACK_MODEL, "Nemotron 3 Nano Omni 30B (free)"),
]
AI_TIMEOUT = 60       # seconds per OpenRouter request (licer/ai.py default arg)
AI_MAX_TOKENS = 1000  # shared reasoning + answer budget (licer/ai.py _post_once)
AI_DAILY_BUDGET = 20  # matches ai_daily_budget in licer_settings.json

LEAGUE_DIR = os.path.join(BASE_DIR, "leagues")
LEAGUE_MANIFEST = os.path.join(LEAGUE_DIR, "manifest.json")

FIXTURES_FILE = "_upcoming_fixtures.csv"

# Logo tooling (tools/make_web_logo.py): logo.jpeg sits in BASE_DIR,
# assets/logo.svg is the fallback; GOLD matches the theme's brand yellow.
GOLD = "#FFD400"
LOGO_DIR = BASE_DIR
LOGO_FALLBACK_DIR = ASSETS_DIR
LOGO_NAMES = ("logo.png", "logo.jpg", "logo.jpeg", "logo.webp", "logo.svg")
LOGO_CROP = (0, 0, 1, 1)  # no crop; fractions of width/height, tool's sentinel
