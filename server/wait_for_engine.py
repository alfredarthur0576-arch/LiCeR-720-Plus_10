"""Wait for the engine to answer before starting the website.

Kept as its own file rather than inline in START_WEB.bat: batch files mangle
parentheses, and a one-liner full of them is a quoting trap.

    python server/wait_for_engine.py [port] [timeout_seconds]
"""
import sys
import time
import urllib.error
import urllib.request


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8720
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 60
    url = f"http://127.0.0.1:{port}/api/health"
    deadline = time.time() + limit
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                r.read()
            print("engine is up")
            return 0
        except (urllib.error.URLError, OSError):
            time.sleep(0.5)
    print("The engine did not start. Look at the other window for an error.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
