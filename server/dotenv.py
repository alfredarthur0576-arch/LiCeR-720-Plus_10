"""
Minimal .env reader.

Deliberately not a dependency: 30 lines is cheaper than a package for reading
KEY=VALUE lines, and the app should stay install-and-run. It supports exactly
what a .env needs here - comments, blank lines, `export ` prefixes, optional `=`
in the value, and quoted values.

Rules:
  * a real environment variable always wins, so a key set in a terminal or in
    the launcher overrides the file;
  * values already present in os.environ are never overwritten;
  * nothing is ever echoed back, so keys do not end up in licer_error.log.
"""
import os
import shlex


def parse(text):
    """Return a dict of the settings in a .env-style string."""
    out = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            try:
                value = shlex.split(value)[0]
            except ValueError:
                value = value[1:-1]
        out[key] = value
    return out


def load(path, override=False):
    """Read path and put anything missing into os.environ.

    Returns the dict that was read (empty if the file is absent) so a caller can
    report which keys it found without exposing their values.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            settings = parse(f.read())
    except (OSError, ValueError):
        return {}
    for k, v in settings.items():
        if override or k not in os.environ:
            os.environ[k] = v
    return settings


def have(settings, key):
    """True if key is present and non-empty - for status display only."""
    return bool((settings.get(key) or "").strip())
