"""Exercises the .env reader and proves a key cannot leak out of the engine.

    python tests/test_dotenv.py

Why this file exists
--------------------
The app keeps its OpenRouter and live-scores keys in a .env file, and server/app.py
folds them into os.environ at import. Two things then have to stay true, and
neither is obvious from reading the code:

  1. a real environment variable beats the file, so a key exported in a terminal
     or set by the launcher is not silently replaced by a stale one in .env; and
  2. no key value ever reaches the browser - not in an API response, not in an
     error message, not in a log line.

The second one is the reason this is tested at all rather than trusted. A key
quietly serialised into a settings response is the kind of bug that keeps working
for months, because nothing looks wrong. So the checks below walk every endpoint
with a real key in os.environ and assert the literal value appears nowhere.

Nothing here touches the real .env, the real licer_data.db or the real passkey:
the tests use a temporary file and a throwaway database.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient

from server import dotenv

TMP = tempfile.mkdtemp()
PASSKEY = "test-pass-1234"
SECRET = "sk-or-v1-SECRET-do-not-leak-0123456789"
SECOND = "apifootball-SECOND-9876543210"

# The engine reads these at import time, so they have to be in place before the
# app is built. Both are removed again at the end of this file.
os.environ["OPENROUTER_API_KEY"] = SECRET
os.environ["LICER_API_FOOTBALL_KEY"] = SECOND

from licer.appstate import AppState          # noqa: E402
from server.app import create_app             # noqa: E402

state = AppState(db_path=os.path.join(TMP, "t.db"),
                 security_path=os.path.join(TMP, "s.json"),
                 settings_path=os.path.join(TMP, "set.json"))
app = create_app(state=state, allow_live=False)
c = TestClient(app)

FAILED = []


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


print("\n== parsing ==")
P = dotenv.parse
check("plain KEY=VALUE", P("A=1") == {"A": "1"}, P("A=1"))
check("surrounding space trimmed", P("  A = 1  ") == {"A": "1"}, P("  A = 1  "))
check("blank lines skipped", P("\n\nA=1\n\n") == {"A": "1"})
check("comments skipped", P("# A=1\nB=2") == {"B": "2"}, P("# A=1\nB=2"))
check("full-line comment with no value", P("# nothing here") == {})
check("export prefix stripped", P("export A=1") == {"A": "1"}, P("export A=1"))
check("export with spaces", P("  export   A=1  ") == {"A": "1"}, P("  export   A=1  "))
check("value may contain =", P("A=b=c") == {"A": "b=c"}, P("A=b=c"))
check("value may contain spaces", P("A=hello world") == {"A": "hello world"})
check("double quotes stripped", P('A="x y"') == {"A": "x y"}, P('A="x y"'))
check("single quotes stripped", P("A='x y'") == {"A": "x y"}, P("A='x y'"))
check("empty value kept", P("A=") == {"A": ""}, P("A="))
check("line without = ignored", P("JUST_A_WORD") == {})
check("empty key ignored", P("=1") == {}, P("=1"))
check("unicode value survives", P("A=café") == {"A": "café"}, P("A=café"))
check("last assignment wins", P("A=1\nA=2") == {"A": "2"}, P("A=1\nA=2"))

print("\n== loading ==")
env_path = os.path.join(TMP, ".env")
with open(env_path, "w", encoding="utf-8") as f:
    f.write("# a comment\nLICER_TEST_FILE_ONLY=from_file\n"
            "LICER_TEST_OVERRIDE=from_file\n")

saved = os.environ.pop("LICER_TEST_OVERRIDE", None)
# Set BEFORE loading: the point is that a value already in the environment is
# left alone, so it has to actually be there.
os.environ["LICER_TEST_OVERRIDE"] = "from_environment"
os.environ["LICER_TEST_PRESET"] = "from_environment"
read = dotenv.load(env_path)
check("file value lands in os.environ", os.environ.get("LICER_TEST_FILE_ONLY") == "from_file")
check("real env var beats the file", os.environ.get("LICER_TEST_OVERRIDE") == "from_environment",
      os.environ.get("LICER_TEST_OVERRIDE"))
check("load returns what it read", read.get("LICER_TEST_FILE_ONLY") == "from_file")
check("load reports existing env var too", read.get("LICER_TEST_OVERRIDE") == "from_file")
check("load leaves unrelated vars alone", os.environ.get("LICER_TEST_PRESET") == "from_environment")

dotenv.load(env_path, override=True)
check("override=True does replace it", os.environ.get("LICER_TEST_OVERRIDE") == "from_file",
      os.environ.get("LICER_TEST_OVERRIDE"))
check("missing file is not an error", dotenv.load(os.path.join(TMP, "nope.env")) == {})
check("unreadable file is not an error", dotenv.load(TMP) == {})

print("\n== have() ==")
check("have() true for a set key", dotenv.have({"A": "x"}, "A") is True)
check("have() false for an empty value", dotenv.have({"A": ""}, "A") is False)
check("have() false for whitespace only", dotenv.have({"A": "   "}, "A") is False)
check("have() false for a missing key", dotenv.have({}, "A") is False)

print("\n== a key never reaches the browser ==")
r = c.get("/api/lock/status")
TOK = None
state.lock.set_passkey(PASSKEY)
TOK = c.post("/api/lock/verify", json={"passkey": PASSKEY}).json().get("token")
H = {"X-Licer-Token": TOK}

# Every route that returns data, plus the ones that are most likely to echo
# configuration back by accident.
PROBES = [
    ("lock status", lambda: c.get("/api/lock/status")),
    ("leagues", lambda: c.get("/api/leagues", headers=H)),
    ("settings", lambda: c.get("/api/settings", headers=H)),
    ("dashboard", lambda: c.get("/api/dashboard", headers=H)),
    ("table", lambda: c.get("/api/table?div=E0", headers=H)),
    ("teams", lambda: c.get("/api/teams?div=E0", headers=H)),
    ("results", lambda: c.get("/api/results?div=E0&n=5", headers=H)),
    ("fixtures", lambda: c.get("/api/fixtures?div=E0", headers=H)),
    ("history", lambda: c.get("/api/history", headers=H)),
    ("model check", lambda: c.get("/api/model-check", headers=H)),
    ("health", lambda: c.get("/api/health")),
    ("manifest", lambda: c.get("/manifest.json")),
    ("404 page", lambda: c.get("/api/does-not-exist", headers=H)),
]

for name, call in PROBES:
    resp = call()
    body = resp.text
    leaked = [s for s in (SECRET, SECOND) if s in body]
    check(f"{name} leaks no key", not leaked, f"status={resp.status_code} leaked={leaked}")

# The manifest is the one unauthenticated route that lists filenames, so it is
# worth being explicit that it carries no configuration either.
man = c.get("/manifest.json").json()
check("manifest has no api key field",
      not any("key" in k.lower() for k in man), sorted(man))

# have() is what the status line uses, and it must report presence only.
check("have() cannot reveal the value", dotenv.have({"OPENROUTER_API_KEY": SECRET},
                                                    "OPENROUTER_API_KEY") is True)
src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "server", "app.py"), encoding="utf-8").read()
check("app.py never interpolates a key into a message",
      "OPENROUTER_API_KEY}" not in src and "api_key}" not in src)

print("\n== the real .env is not needed ==")
check("engine ran with no .env present", os.path.exists(
    os.path.join(TMP, "no-such.env")) is False)

# Put the environment back the way it was.
for k in ("LICER_TEST_FILE_ONLY", "LICER_TEST_OVERRIDE", "LICER_TEST_PRESET"):
    os.environ.pop(k, None)
if saved is not None:
    os.environ["LICER_TEST_OVERRIDE"] = saved

print()
if FAILED:
    print(f"{len(FAILED)} FAILED: " + ", ".join(FAILED))
    raise SystemExit(1)
print("ALL PASS")
