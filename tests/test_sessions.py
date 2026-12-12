"""Sessions survive an engine restart, and logout actually revokes.

    python tests/test_sessions.py

Each check runs in a REAL separate python process. That is the whole point: a
test that keeps one interpreter alive would keep the in-memory session dict
alive too, and would pass while the feature did nothing. Restarting the engine
is exactly the situation this exists for - adding a live API key, a code change,
a crashed window - and every one of those previously cost a passkey re-type.

What must hold:
  * a token issued before a restart still works after it
  * a FORGED token never works, in this process or the next
  * logging out really revokes, even from a process that never saw the token
  * unlocking in a new process does NOT wipe other browsers' sessions
  * an expired entry is refused and cleaned off disk
  * a corrupt file locks you out politely instead of crashing
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

FAILED = []
PASSKEY = "hunter2"
PROTECTED = "/api/settings"


def check(name, cond, extra=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}  {extra}")
        FAILED.append(name)


def child(body, data_dir):
    """Run one snippet in a genuinely separate interpreter."""
    script = (
        "import sys, os, warnings, json\n"
        "sys.path.insert(0, %r)\n"
        "warnings.filterwarnings('ignore')\n"
        "from licer.appstate import AppState\n"
        "from server.app import create_app\n"
        "from fastapi.testclient import TestClient\n"
        "D = %r\n"
        "def mk():\n"
        "    st = AppState(security_path=os.path.join(D,'sec.json'),\n"
        "                  data_dir=D, settings_path=os.path.join(D,'set.json'))\n"
        "    return st, TestClient(create_app(state=st, allow_live=False))\n"
        "def status(c, tok):\n"
        "    return c.get(%r, headers={'X-Licer-Token': tok}).status_code\n"
        % (ROOT, data_dir, PROTECTED)
    ) + body
    out = subprocess.run([sys.executable, "-W", "ignore", "-c", script],
                         capture_output=True, text=True)
    if out.returncode != 0:
        return None, out.stderr.strip().splitlines()[-3:]
    return out.stdout.strip(), None


def status(c, tok):
    return c.get(PROTECTED, headers={"X-Licer-Token": tok}).status_code


def main():
    d = tempfile.mkdtemp()
    sess = os.path.join(d, "sessions.json")
    tokfile = os.path.join(d, "tok.txt")

    print("\n== a session issued before a restart still works after it ==")
    out, err = child(
        "st, c = mk()\n"
        "st.lock.set_passkey(%r)\n"
        "tok = c.post('/api/lock/verify', json={'passkey':%r}).json()['token']\n"
        "open(os.path.join(D,'tok.txt'),'w').write(tok)\n"
        "print(status(c, tok))\n" % (PASSKEY, PASSKEY), d)
    check("first process authenticates", out == "200", (out, err))
    if out is None:
        return
    tok = open(tokfile).read()

    check("the session file was written", os.path.exists(sess))
    saved = json.load(open(sess))
    check("and it holds exactly the one token", list(saved) == [tok], list(saved))

    out, err = child(
        "st, c = mk()\n"
        "tok = open(os.path.join(D,'tok.txt')).read()\n"
        "print(status(c, tok))\n", d)
    check("a NEW process accepts the old token", out == "200", (out, err))

    print("\n== a forged token is refused, in this process and the next ==")
    out, err = child(
        "st, c = mk()\n"
        "print(status(c, 'forged-nonsense'))\n", d)
    check("forged token refused", out == "401", (out, err))

    out, err = child(
        "st, c = mk()\n"
        "tok = open(os.path.join(D,'tok.txt')).read()\n"
        "print(status(c, 'forged-nonsense'), status(c, tok))\n", d)
    check("forged refused while the real one still works",
          out == "401 200", (out, err))

    print("\n== logging out really revokes, even from a process that never saw it ==")
    # This is the bug worth guarding. drop_session used to be a no-op when the
    # token was not already in memory, so logging out after a restart returned
    # success while leaving a valid credential sitting on disk.
    out, err = child(
        "st, c = mk()\n"
        "tok = open(os.path.join(D,'tok.txt')).read()\n"
        "c.post('/api/lock/logout', headers={'X-Licer-Token': tok})\n"
        "print('done')\n", d)
    check("logout is accepted", out == "done", (out, err))

    out, err = child(
        "st, c = mk()\n"
        "tok = open(os.path.join(D,'tok.txt')).read()\n"
        "print(status(c, tok))\n", d)
    check("the revoked token is refused by a new process", out == "401", (out, err))
    check("and it is gone from disk too",
          tok not in json.load(open(sess)), list(json.load(open(sess))))

    print("\n== a second unlock must not log the first browser out ==")
    # Also worth guarding: saving before reading replaced the file with just
    # the new token, which quietly signed out every other device.
    out, err = child(
        "st, c = mk()\n"
        "a = c.post('/api/lock/verify', json={'passkey':%r}).json()['token']\n"
        "open(os.path.join(D,'a.txt'),'w').write(a)\n"
        "print('ok')\n" % PASSKEY, d)
    check("first browser unlocks", out == "ok", (out, err))
    out, err = child(
        "st, c = mk()\n"
        "b = c.post('/api/lock/verify', json={'passkey':%r}).json()['token']\n"
        "open(os.path.join(D,'b.txt'),'w').write(b)\n"
        "print('ok')\n" % PASSKEY, d)
    check("second browser unlocks", out == "ok", (out, err))

    out, err = child(
        "st, c = mk()\n"
        "a = open(os.path.join(D,'a.txt')).read()\n"
        "print(status(c, a))\n", d)
    check("the FIRST browser is still signed in", out == "200", (out, err))

    print("\n== an expired session is refused and cleaned off disk ==")
    saved = json.load(open(sess))
    for k in saved:
        saved[k] = 1.0            # 1970
    json.dump(saved, open(sess, "w"))
    out, err = child(
        "st, c = mk()\n"
        "b = open(os.path.join(D,'b.txt')).read()\n"
        "print(status(c, b))\n", d)
    check("an expired token is refused", out == "401", (out, err))

    print("\n== a corrupt file locks you out instead of crashing ==")
    open(sess, "w").write("{not json at all")
    out, err = child(
        "st, c = mk()\n"
        "print(status(c, 'anything'))\n", d)
    check("corrupt file -> a 401, not a traceback", out == "401", (out, err))
    out, err = child(
        "st, c = mk()\n"
        "b = c.post('/api/lock/verify', json={'passkey':%r}).json()['token']\n"
        "print(status(c, b))\n" % PASSKEY, d)
    check("and you can still unlock afterwards", out == "200", (out, err))
    check("the file was replaced with valid json",
          isinstance(json.load(open(sess)), dict))

    print("\n== junk in the file is ignored rather than trusted ==")
    # A hand-edited or corrupted file must not be able to conjure a session.
    # Expiry has to be a real number and real future timestamp.
    json.dump({"not-a-token": "soon", "wrong-type": 9.0, 12345: 9e99},
              open(sess, "w"))
    out, err = child(
        "st, c = mk()\n"
        "print(status(c, 'not-a-token'), status(c, 'wrong-type'))\n", d)
    check("a string expiry is not a session", out == "401 401", (out, err))

    print()
    if FAILED:
        print(f"{len(FAILED)} FAILED: {FAILED}")
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()