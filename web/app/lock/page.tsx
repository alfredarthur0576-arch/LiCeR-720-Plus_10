"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import { noteUnlockedGesture } from "@/components/MusicProvider";

/**
 * The passkey screen. Nothing else in the app renders until a session exists,
 * because every other endpoint returns 401 without one.
 *
 * If no passkey has been set yet the desktop app asks for one on first run, so
 * the same is offered here - otherwise a fresh install would be unreachable
 * from the web.
 */
export default function LockScreen() {
  const router = useRouter();
  const [passkey, setPasskey] = useState("");
  const [confirm, setConfirm] = useState("");
  const [mode, setMode] = useState<"unlock" | "create">("unlock");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lockedFor, setLockedFor] = useState(0);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const s = await api.lockStatus();
        if (!alive) return;
        setLockedFor(s.secondsLocked);
        setMode(s.hasPasskey ? "unlock" : "create");
      } catch {
        if (alive) setError("Could not reach the engine. Is it running?");
      } finally {
        if (alive) setReady(true);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  // Count the lockout down so the button re-enables when it expires.
  useEffect(() => {
    if (lockedFor <= 0) return;
    const id = setInterval(() => setLockedFor((n) => Math.max(0, n - 1)), 1000);
    return () => clearInterval(id);
  }, [lockedFor]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy || lockedFor > 0) return;
    setError("");
    setBusy(true);
    try {
      if (mode === "create") {
        if (passkey.length < 4) throw new ApiError(400, "Use at least 4 characters.");
        if (passkey !== confirm) throw new ApiError(400, "The two passkeys do not match.");
        await api.setPasskey(passkey);
      } else {
        await api.unlock(passkey);
      }
      // Pressing Unlock is a real user gesture, and the only one the music
      // player is guaranteed before its first render. Recorded before the
      // redirect so the provider can start with sound rather than muted.
      noteUnlockedGesture();
      router.replace("/");
      router.refresh();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Something went wrong.";
      setError(msg);
      if (msg.toLowerCase().includes("wait")) {
        const n = parseInt(msg.match(/(\d+)s/)?.[1] ?? "0", 10);
        if (n > 0) setLockedFor(n);
      }
      setPasskey("");
    } finally {
      setBusy(false);
    }
  };

  const blocked = lockedFor > 0;

  return (
    <div className="flex min-h-screen items-center justify-center bg-bg px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center gap-2">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.png" alt="" width={84} height={84} className="rounded-full" />
          <h1 className="text-title font-extrabold tracking-tight text-gold-ink">LiCeR-720+</h1>
          <p className="text-sm text-muted">
            {mode === "create" ? "No passkey set yet" : "Enter your passkey"}
          </p>
        </div>

        <form onSubmit={submit} className="card space-y-3 p-5">
          <div>
            <label htmlFor="pk" className="eyebrow mb-1.5 block">
              Passkey
            </label>
            <input
              id="pk"
              type="password"
              autoComplete="current-password"
              autoFocus
              className="input"
              placeholder="Your passkey"
              value={passkey}
              disabled={busy || blocked}
              onChange={(e) => setPasskey(e.target.value)}
            />
          </div>

          {mode === "create" && (
            <div>
              <label htmlFor="pk2" className="eyebrow mb-1.5 block">
                Repeat passkey
              </label>
              <input
                id="pk2"
                type="password"
                autoComplete="new-password"
                className="input"
                value={confirm}
                disabled={busy || blocked}
                onChange={(e) => setConfirm(e.target.value)}
              />
            </div>
          )}

          {error && (
            <p className="rounded-xl border border-red/40 bg-red-soft px-3 py-2 text-sm text-red-ink">
              {error}
            </p>
          )}

          {blocked && (
            <p className="text-center text-sm text-red-ink">
              Too many wrong tries. Try again in {lockedFor}s.
            </p>
          )}

          <button
            type="submit"
            className="btn btn-primary w-full"
            disabled={busy || blocked || !ready || !passkey}
          >
            {busy ? "Checking…" : mode === "create" ? "Create passkey" : "Unlock"}
          </button>
        </form>

        <p className="mt-4 text-center text-micro text-faint">
          The passkey protects this app on your own machine. It is never sent anywhere.
        </p>
      </div>
    </div>
  );
}
