"""
Check the OpenRouter key without ever printing it.

    python tools/check_key.py            is a key configured, and does it work?
    python tools/check_key.py --quota    also ask how many requests are left today

Why this exists
---------------
A key that has been pasted into a chat, a screenshot or a bug report should be
treated as compromised and replaced. The awkward part is that .env is the only
place the key lives - licer_settings.json deliberately stores no key - so
"did I rotate it?" is a question you cannot answer by looking at the app.

This prints the key's length and a short SHA-256 prefix, never the key itself.
Compare the fingerprint before and after rotating: if they differ, the new key
is the one the app will use.

It also makes a real, tiny request so a key that is present but dead (revoked,
typo'd, or out of credit) is reported as broken rather than as working.
"""
import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import dotenv          # noqa: E402
from licer.config import AI_MODEL, BASE_DIR  # noqa: E402

ENV_FILE = os.path.join(BASE_DIR, ".env")
UA = {"User-Agent": "LiCeR-720/2.0 (personal football analysis tool; local use)"}


def fingerprint(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12].upper()


def show(where, value):
    if not value:
        print(f"  {where:22} not set")
        return None
    value = value.strip()
    if not value:
        print(f"  {where:22} set but EMPTY")
        return None
    print(f"  {where:22} {len(value)} chars, fingerprint {fingerprint(value)}")
    return value


def get_json(url, key, timeout=45):
    req = urllib.request.Request(url, headers={**UA, "Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    ap = argparse.ArgumentParser(description="Check the OpenRouter key without printing it")
    ap.add_argument("--quota", action="store_true",
                    help="also report how many free-model requests are left today")
    args = ap.parse_args()

    print(f"env file: {ENV_FILE}")
    from_file = dotenv.load(ENV_FILE).get("OPENROUTER_API_KEY")
    key = show("in .env", from_file)
    env_key = show("in environment", os.environ.get("OPENROUTER_API_KEY"))

    if env_key and key and env_key != key:
        print("\n  WARNING: .env and the environment hold DIFFERENT keys.")
        print("  The environment wins, because dotenv never overwrites an existing")
        print("  variable. Edit the .env file AND clear the other one, or the new")
        print("  key will be ignored.")

    if not key and not env_key:
        print("\n  No OpenRouter key configured. AI commentary stays off.")
        print("  Put OPENROUTER_API_KEY=... in the .env file next to the app.")
        return 1

    key = key or env_key
    print("\n  Testing it with one tiny request...")
    body = json.dumps({
        # Read from the config rather than written out here, so this cannot
        # quietly go on testing a different model from the one the app uses.
        "model": AI_MODEL,
        "messages": [{"role": "user", "content": "Reply with exactly: OK"}],
        # 8 was enough for an ordinary model and useless for a reasoning one.
        # gpt-oss spends part of its budget thinking before answering, so with 8
        # it returned an empty reply and this check cheerfully reported "works"
        # while proving nothing about whether the app could use the model.
        "max_tokens": 256,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions", data=body,
        headers={**UA,
                 "Authorization": f"Bearer {key}",     # <- the whole point of the test
                 "Content-Type": "application/json",
                 "HTTP-Referer": "http://127.0.0.1:3000", "X-Title": "LiCeR-720+ key check"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body_txt = exc.read().decode("utf-8", "replace")
        print(f"  FAILED: HTTP {exc.code}")
        try:
            msg = (json.loads(body_txt).get("error") or {}).get("message") or body_txt
        except ValueError:
            msg = body_txt
        print(f"  {str(msg)[:220]}")
        print("\n  401 = revoked or wrong. 402 = out of credit.")
        return 1
    except Exception as exc:
        print(f"  FAILED: {type(exc).__name__}: {exc}")
        return 1

    ch = d.get("choices") or []
    msg = (ch[0].get("message") or {}) if ch else {}
    reply = msg.get("content", "") or ""
    cost = (d.get("usage") or {}).get("cost")

    if not reply.strip():
        # A key that authenticates but yields nothing usable is not a working
        # key for this app. Reasoning models can burn the whole budget before
        # answering, so say what happened instead of reporting success.
        reasoning = msg.get("reasoning") or msg.get("reasoning_content") or ""
        finish = (ch[0].get("finish_reason") or "?") if ch else "?"
        print(f"  KEY WORKS but the model returned no answer "
              f"(finish_reason={finish}"
              + (f", {len(reasoning)} chars of reasoning" if reasoning else "")
              + ").")
        print("  The app would fall back or show the empty-answer error.")
        return 1

    print(f"  works. model={d.get('model')} reply={reply[:20]!r}"
          + (f" cost=${cost:.8f}" if isinstance(cost, (int, float)) else ""))
    if msg.get("reasoning"):
        print("  (reasoning model: answered after a reasoning pass)")

    if args.quota:
        print("\n  Free-model quota:")
        try:
            k = get_json("https://openrouter.ai/api/v1/key", key)
            free = (k.get("data") or {}).get("free_model_daily_requests") or {}
            print(f"    used {free.get('used')} / limit {free.get('limit')}"
                  f"  (remaining {free.get('remaining')})")
        except Exception as exc:
            print(f"    could not read the quota: {type(exc).__name__}: {exc}")

    print("\n  If you rotate the key, run this again and check the fingerprint changed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
