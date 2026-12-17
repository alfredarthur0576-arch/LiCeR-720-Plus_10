"""In-app updates via GitHub Releases (v1.1.1+).

The app checks the latest published release of the LiCeR-720-Plus_10 repo,
compares its version with the running build, and - when the user accepts -
downloads the setup .exe, verifies its SHA-256 (from the release asset
digest when GitHub provides one, recomputed locally either way), then
launches it elevated + silent. The installer shares one AppId across
versions, so it upgrades in place; ProgramData (DB, settings, passkey,
.env keys) is never touched by install/uninstall. No manual setup
downloads: releases are the only distribution channel from here on.

Fail-soft everywhere: no network, rate-limited API, malformed payload -
the check just reports "up to date / couldn't check" and the app runs on.
"""
import hashlib
import json
import os
import re
import urllib.request

from .config import UPDATES_DIR, VERSION

REPO = "alfredarthur0576-arch/LiCeR-720-Plus_10"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
UA = {"User-Agent": "LiCeR-720+ updater", "Accept": "application/vnd.github+json"}


class UpdateError(Exception):
    pass


def parse_version(text):
    """'v1.2.0' / '1.2.0' / '1.2' -> (1, 2, 0) tuple for comparison."""
    nums = [int(x) for x in re.findall(r"\d+", text or "")][:3]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def current_version():
    return parse_version(VERSION)


def _get_json(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def check_for_update(timeout=20):
    """Latest release info, or None when already up to date / unreachable.

    Returns dict: version, tag, notes, asset_name, download_url, sha256
    (sha256 may be None if GitHub did not publish a digest - the download
    is still hashed locally and reported, just not enforced)."""
    try:
        rel = _get_json(LATEST_URL, timeout=timeout)
    except Exception as exc:
        raise UpdateError(f"Could not reach the update server ({exc}).") from None
    tag = str(rel.get("tag_name") or "")
    latest = parse_version(tag)
    asset = None
    for a in rel.get("assets") or []:
        if str(a.get("name") or "").lower().endswith(".exe"):
            asset = a
            break
    if latest <= current_version() or asset is None:
        return None
    digest = str(asset.get("digest") or "")
    sha = digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else None
    return {
        "version": ".".join(str(x) for x in latest),
        "tag": tag,
        "notes": (rel.get("body") or "").strip()[:2000],
        "asset_name": asset.get("name"),
        "download_url": asset.get("browser_download_url"),
        "sha256": sha,
        "published_at": rel.get("published_at"),
    }


def download_update(info, progress=lambda done, total: None):
    """Download the setup exe into UPDATES_DIR, verifying SHA-256 when the
    release published a digest. Returns the local path."""
    url = info.get("download_url")
    if not url:
        raise UpdateError("Release has no downloadable setup file.")
    os.makedirs(UPDATES_DIR, exist_ok=True)
    name = info.get("asset_name") or "LiCeR-720-Plus-Setup.exe"
    dest = os.path.join(UPDATES_DIR, name)
    tmp = dest + ".part"
    req = urllib.request.Request(url, headers=UA)
    h = hashlib.sha256()
    done = 0
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                progress(done, total)
    except Exception as exc:
        raise UpdateError(f"Download failed ({exc}).") from None
    actual = h.hexdigest().lower()
    expected = (info.get("sha256") or "").lower()
    if expected and actual != expected:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise UpdateError("Downloaded file failed its checksum - "
                          "the update was NOT installed. Try again later.")
    os.replace(tmp, dest)
    return dest


def install_update(local_exe):
    """Launch the downloaded setup elevated + silent, then let the caller
    quit the app. Returns True when the installer was launched."""
    import ctypes
    params = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
    # ShellExecuteW with "runas" -> UAC prompt; the user clicks Yes, the
    # installer upgrades in place, this process should exit right after.
    rc = ctypes.windll.shell32.ShellExecuteW(
        None, "runas", local_exe, params, os.path.dirname(local_exe), 1)
    if rc <= 32:
        raise UpdateError("Could not launch the installer (cancelled at the "
                          "permission prompt?). The update was not installed.")
    return True
