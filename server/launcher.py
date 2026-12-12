"""
Start both processes: the engine and the website.

    python server/launcher.py

This used to be written as a .bat file, which was a mistake. Batch treats
parentheses as block delimiters, has a fragile if/else binding rule, and every
fix for one syntax error revealed another. All of that is invisible in Python
and, more importantly, testable.

What it does, in order:
  1. finds Node.js, including the case where the installer put it on disk but
     could not write it to PATH (which is what happens on a machine with no
     machine-level Path value - the install reports success and every terminal
     then says "'npm' is not recognized")
  2. installs the website's dependencies if they are missing
  3. starts the engine, waits for it to answer, and shows its output if it dies
  4. starts the website and waits; Ctrl+C stops both

Pass --no-website to run just the engine, or --engine-only as the short form.
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(ROOT, "web")
HOST = "127.0.0.1"
ENGINE_PORT = 8720
WEB_PORT = 3000
URL = f"http://{HOST}:{WEB_PORT}"

IS_WINDOWS = os.name == "nt"


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------
def node_candidates():
    """Places Node.js is normally installed, most likely first."""
    out = []
    if IS_WINDOWS:
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        out += [
            os.path.join(pf, "nodejs"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "nodejs"),
            r"C:\nodejs",
        ]
    out += ["/usr/local/bin", "/usr/bin", "/opt/homebrew/bin"]
    return [d for d in out if d]


def find_node():
    """Return (node_exe, npm_cmd) or (None, None), fixing PATH as a side effect.

    The PATH fix matters: on a machine with no machine-level Path value the
    Node installer cannot register itself, so the files exist but nothing can
    find them. Rather than making the user repair PATH by hand, prepend the
    folder to this process's PATH - which is inherited by both children.
    """
    node = shutil.which("node")
    if node:
        npm = shutil.which("npm")
        if IS_WINDOWS and npm is None:
            npm = os.path.join(os.path.dirname(node), "npm.cmd")
        return node, npm

    for d in node_candidates():
        exe = os.path.join(d, "node.exe" if IS_WINDOWS else "node")
        if os.path.exists(exe):
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
            print(f"  Node.js is not on your PATH - using {d} for this run.")
            return exe, os.path.join(d, "npm.cmd" if IS_WINDOWS else "npm")
    return None, None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def engine_up(port=ENGINE_PORT, timeout=1.0):
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/health", timeout=timeout) as r:
            return r.read()
    except (urllib.error.URLError, OSError):
        return None


def wait_for_engine(port=ENGINE_PORT, limit=60):
    deadline = time.time() + limit
    while time.time() < deadline:
        if engine_up(port):
            return True
        time.sleep(0.5)
    return False


def run(cmd, **kw):
    return subprocess.run(cmd, cwd=kw.pop("cwd", None), **kw)


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Start LiCeR-720+")
    ap.add_argument("--no-website", "--engine-only", action="store_true",
                    dest="engine_only", help="start only the Python engine")
    ap.add_argument("--port", type=int, default=ENGINE_PORT)
    ap.add_argument("--host", default=HOST)
    args = ap.parse_args()
    port = args.port

    # Line-buffer stdout. Without this, everything printed below is swallowed
    # until the process exits when output is redirected (running the .bat from
    # another script, or a CI log) - and the one line that matters, telling you
    # the URL to open, would never appear.
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass

    print()
    print("LiCeR-720+")
    print("=" * 60)
    print()

    node = npm = None
    if not args.engine_only:
        node, npm = find_node()
        if not node:
            print("  Node.js was not found, and not in any of the usual places.")
            print()
            print("  Install the LTS build from  https://nodejs.org  and run this again")
            print("  in a NEW terminal. The website cannot start without it.")
            print()
            return 1
        print(f"  Node.js: {node}")

    # -- website dependencies -----------------------------------------
    if not args.engine_only and not os.path.isdir(os.path.join(WEB, "node_modules")):
        print()
        print("  First run - installing the website's dependencies, about a minute...")
        r = run([npm, "install"], cwd=WEB)
        if r.returncode != 0:
            print()
            print("  npm install failed. See the error above.")
            return 1

    # -- engine -------------------------------------------------------
    print()
    print(f"  Starting the engine on {HOST}:{port} ...")
    engine = subprocess.Popen(
        [sys.executable, "-W", "ignore", os.path.join("server", "app.py"),
         "--host", args.host, "--port", str(port)],
        cwd=ROOT,
    )

    if not wait_for_engine(port):
        print()
        print("  The engine did not start. Anything it printed is above.")
        engine.terminate()
        return 1
    print("  Engine is up.")

    if args.engine_only:
        print()
        print("  Running the engine only. Ctrl+C to stop.")
        try:
            engine.wait()
        except KeyboardInterrupt:
            engine.terminate()
        return 0

    # -- website ------------------------------------------------------
    print(f"  Starting the website on {URL}")
    print()
    print("  " + "-" * 56)
    print(f"   Open  {URL}  in your browser")
    print("  " + "-" * 56)
    print()
    print("  Ctrl+C here stops both. Leave this window open otherwise.")
    print()

    site = subprocess.Popen([npm, "run", "dev"], cwd=WEB)

    try:
        site.wait()
    except KeyboardInterrupt:
        print()
        print("  Stopping...")
    finally:
        for p in (site, engine):
            if p and p.poll() is None:
                p.terminate()
        for p in (site, engine):
            if p:
                try:
                    p.wait(timeout=5)
                except Exception:
                    p.kill()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
