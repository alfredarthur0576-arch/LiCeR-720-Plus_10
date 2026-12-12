"""A throwaway engine for browser testing: its own database, its own settings
file, a known passkey, and a different port. The real licer_data.db and the
user's passkey are never touched.

    python tests/webtest_engine.py [port]
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PASSKEY = "browser-test-1234"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8721

d = os.environ.get("LICER_WEBTEST_DIR") or os.path.join(tempfile.gettempdir(), "opencode", "webtest")
os.makedirs(d, exist_ok=True)

from licer.appstate import AppState
from server.app import create_app

state = AppState(db_path=os.path.join(d, "t.db"),
                 security_path=os.path.join(d, "s.json"),
                 settings_path=os.path.join(d, "set.json"))
if not state.lock.has_passkey():
    state.lock.set_passkey(PASSKEY)
state.set_setting("ai_daily_budget", 20)

import uvicorn

print(f"throwaway engine on 127.0.0.1:{PORT}  passkey={PASSKEY!r}  dir={d}", flush=True)
uvicorn.run(create_app(state=state, allow_live=False), host="127.0.0.1", port=PORT)
