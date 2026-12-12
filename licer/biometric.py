"""
Optional Windows Hello unlock (fingerprint, face, or Windows PIN), sitting
alongside the app's own passkey - never replacing it.

This only ever does anything on Windows, and only when Windows Hello is
already set up on the PC. Everywhere else it quietly reports itself as
unavailable, and the app just uses the passkey as normal. Needs the
optional 'winsdk' package (Windows only):   pip install winsdk

This talks to a real Windows system API that cannot be tried out on this
project's own build machine, so treat this file as the least tested part
of the app - if it misbehaves on your PC, the passkey box is always still
there as a fallback, and whatever error appears here is worth sending over.
"""
import sys


def _enum_value(cls, *names):
    """winsdk sometimes exposes an enum member as ALL_CAPS and sometimes as
    PascalCase depending on version - try a few spellings rather than
    guessing wrong and silently never matching."""
    for name in names:
        v = getattr(cls, name, None)
        if v is not None:
            return v
    return None


def _load():
    if sys.platform != "win32":
        return None
    try:
        from winsdk.windows.security.credentials.ui import (
            UserConsentVerifier, UserConsentVerifierAvailability,
            UserConsentVerificationResult)
        return UserConsentVerifier, UserConsentVerifierAvailability, UserConsentVerificationResult
    except Exception:
        return None


def available():
    """True only if Windows Hello is actually set up and usable right now."""
    loaded = _load()
    if not loaded:
        return False
    Verifier, Availability, _ = loaded
    ok_value = _enum_value(Availability, "AVAILABLE", "Available")
    try:
        import asyncio
        result = asyncio.run(Verifier.check_availability_async())
        return ok_value is not None and result == ok_value
    except Exception:
        return False


def verify(message="Unlock LiCeR-720+"):
    """Prompt Windows Hello (fingerprint / face / Windows PIN). Returns (ok, message)."""
    loaded = _load()
    if not loaded:
        return False, ("Windows Hello is only available on Windows, with the winsdk "
                       "package installed (pip install winsdk).")
    Verifier, _, Result = loaded
    try:
        import asyncio
        result = asyncio.run(Verifier.request_verification_async(message))
    except Exception as exc:
        return False, f"Windows Hello could not run: {exc}"
    verified = _enum_value(Result, "VERIFIED", "Verified")
    if verified is not None and result == verified:
        return True, ""
    labels = {
        _enum_value(Result, "DEVICE_NOT_PRESENT", "DeviceNotPresent"): "No fingerprint/face sensor found.",
        _enum_value(Result, "NOT_CONFIGURED_FOR_USER", "NotConfiguredForUser"):
            "Windows Hello isn't set up for your Windows account yet.",
        _enum_value(Result, "DISABLED_BY_POLICY", "DisabledByPolicy"):
            "Windows Hello is turned off by a system policy on this PC.",
        _enum_value(Result, "DEVICE_BUSY", "DeviceBusy"): "The sensor is busy - try again.",
    }
    return False, labels.get(result, "Windows Hello did not verify you. Use the PIN instead.")
