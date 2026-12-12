"""
Passkey (PIN / passphrase) lock.

The passkey is never stored. Only a salted PBKDF2-SHA256 hash is saved.
After 5 wrong tries the app locks for a growing delay, and that delay
survives closing and reopening the app.
"""
import hashlib
import hmac
import json
import os
import time

ITERATIONS = 200_000
MIN_LENGTH = 4
MAX_FREE_TRIES = 5


class PasskeyLock:
    def __init__(self, path):
        self.path = path

    # -- storage -------------------------------------------------------
    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save(self, data):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, self.path)

    @staticmethod
    def _hash(passkey, salt):
        return hashlib.pbkdf2_hmac("sha256", passkey.encode("utf-8"), salt, ITERATIONS)

    # -- public --------------------------------------------------------
    def has_passkey(self):
        d = self._load()
        return bool(d.get("hash") and d.get("salt"))

    def set_passkey(self, passkey):
        if len(passkey) < MIN_LENGTH:
            raise ValueError(f"Passkey must be at least {MIN_LENGTH} characters.")
        salt = os.urandom(16)
        self._save({"salt": salt.hex(), "hash": self._hash(passkey, salt).hex(),
                    "fails": 0, "locked_until": 0})

    def seconds_locked(self):
        d = self._load()
        return max(0, int(d.get("locked_until", 0) - time.time() + 0.999))

    def verify(self, passkey):
        """Return (ok, message)."""
        d = self._load()
        if not d.get("hash"):
            return False, "No passkey has been set yet."
        wait = self.seconds_locked()
        if wait > 0:
            return False, f"Too many wrong tries. Wait {wait}s."
        salt = bytes.fromhex(d["salt"])
        ok = hmac.compare_digest(self._hash(passkey, salt), bytes.fromhex(d["hash"]))
        if ok:
            d["fails"] = 0
            d["locked_until"] = 0
            self._save(d)
            return True, ""
        d["fails"] = int(d.get("fails", 0)) + 1
        msg = "Wrong passkey."
        if d["fails"] >= MAX_FREE_TRIES:
            extra = d["fails"] - MAX_FREE_TRIES
            delay = min(30 * (2 ** extra), 900)
            d["locked_until"] = time.time() + delay
            msg = f"Wrong passkey. Locked for {delay}s."
        self._save(d)
        return False, msg

    def change_passkey(self, old, new):
        ok, msg = self.verify(old)
        if not ok:
            return False, msg
        self.set_passkey(new)
        return True, ""
