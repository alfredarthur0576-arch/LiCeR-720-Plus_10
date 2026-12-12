"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import LeagueLogo from "@/components/LeagueLogo";
import type { Quota, Settings } from "@/lib/types";

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="eyebrow mb-1.5 block">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-micro text-faint">{hint}</span>}
    </label>
  );
}

export default function SettingsPage() {
  const [s, setS] = useState<Settings | null>(null);
  const [quota, setQuota] = useState<Quota | null>(null);
  const [key, setKey] = useState("");
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const [testingLive, setTestingLive] = useState(false);
  const [liveNote, setLiveNote] = useState("");
  const [liveNoteOk, setLiveNoteOk] = useState(true);

  const load = useCallback(async () => {
    try {
      setS(await api.settings());
      setErr("");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not load settings.");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async (patch: Parameters<typeof api.saveSettings>[0]) => {
    setNote("");
    try {
      setS(await api.saveSettings(patch));
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : "Could not save that.");
    }
  };

  const saveKey = async (which: "ai" | "live") => {
    setNote("");
    try {
      await api.setKey(which, key);
      setKey("");
      await load();
      setNote(which === "ai" ? "AI key saved." : "Live-scores key saved.");
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : "Could not save that key.");
    }
  };

  // The live feed has no visible failure mode of its own - no key and a quiet
  // evening both produce an empty page - so this is the only place that can say
  // which one it is, and how much of what came back is in the user's leagues.
  const testLive = async () => {
    setTestingLive(true);
    setLiveNote("");
    try {
      setLiveNote((await api.liveTest()).message);
      setLiveNoteOk(true);
      await load();
    } catch (e) {
      setLiveNote(e instanceof ApiError ? e.message : "Could not reach the live feed.");
      setLiveNoteOk(false);
    } finally {
      setTestingLive(false);
    }
  };

  const checkQuota = async () => {
    setNote("Checking...");
    try {
      setQuota(await api.quota());
      setNote("");
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : "Could not read the quota.");
    }
  };

  const reload = async () => {
    setNote("Reloading data...");
    try {
      const r = await api.reloadData();
      await load();
      setNote(`Reloaded ${r.files.length} file(s).${r.problems.length ? " Skipped: " + r.problems.join("; ") : ""}`);
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : "Could not reload.");
    }
  };

  if (err) {
    return (
      <p className="rounded-xl2 border border-red/40 bg-red-soft px-4 py-3 text-sm text-red-ink">
        {err}
      </p>
    );
  }

  if (!s) return <p className="py-16 text-center text-sm text-muted">Loading settings...</p>;

  const missing = Object.entries(s.leagues).filter(([, v]) => !v.loaded);

  return (
    <div className="space-y-4">
      <h1 className="text-display font-bold tracking-tight">Settings</h1>

      {/* -- data -- */}
      <section className="card p-4">
        <h2 className="mb-3 text-lead font-semibold">Data</h2>
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr>
                <th className="th">League</th>
                <th className="th">Code</th>
                <th className="th text-right">Status</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(s.leagues).map(([code, v]) => (
                <tr key={code} className="border-t border-border/50">
                  <td className="td">
                    <span className="inline-flex items-center gap-2.5">
                      <LeagueLogo div={code} height={18} />
                      {v.name}
                    </span>
                  </td>
                  <td className="td font-mono text-muted">{code}</td>
                  <td
                    className={`td text-right font-bold ${v.loaded ? "text-green-ink" : "text-faint"}`}
                  >
                    {v.loaded ? "Loaded" : "No CSV found"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {missing.length > 0 && (
          <p className="mt-3 rounded-xl border border-gold/40 bg-gold-soft px-3 py-2 text-sm text-gold-ink">
            Missing: {missing.map(([, v]) => v.name).join(", ")}. Save each league&apos;s
            football-data.co.uk CSV into the data folder and press Reload.
          </p>
        )}
        <div className="no-print mt-3">
          <button className="btn" onClick={() => void reload()}>
            Reload data
          </button>
        </div>
      </section>

      {/* -- ai -- */}
      <section className="card p-4">
        <h2 className="mb-1 text-lead font-semibold">AI commentary</h2>
        <p className="mb-3 text-sm text-muted">
          An OpenRouter model writes a plain-English read of the numbers the statistical model
          produced. It never calculates or changes a probability. Both default models are free, so
          this costs nothing.
        </p>

        <div className="space-y-3">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={s.ai.enabled}
              onChange={(e) => void save({ aiEnabled: e.target.checked })}
              className="h-4 w-4 accent-[rgb(var(--gold))]"
            />
            Write AI commentary after each match
          </label>

          <Field
            label="API key"
            hint={
              s.ai.configured
                ? `Configured from the ${s.ai.keySource === "environment" ? ".env file" : "settings"}. ${
                    s.ai.envFileFound ? "It is never sent to the browser." : ""
                  }`
                : "No key yet. Put OPENROUTER_API_KEY in .env, or paste one here."
            }
          >
            <div className="flex gap-2">
              <input
                type="password"
                className="input"
                placeholder={s.ai.configured ? "Replace the stored key" : "sk-or-v1-..."}
                value={key}
                onChange={(e) => setKey(e.target.value)}
              />
              <button className="btn" disabled={!key} onClick={() => void saveKey("ai")}>
                Save
              </button>
            </div>
          </Field>

          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Model">
              <select
                className="input"
                value={s.ai.model}
                onChange={(e) => void save({ aiModel: e.target.value })}
              >
                {s.ai.models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="If that model is unavailable">
              <select
                className="input"
                value={s.ai.fallbackModel}
                onChange={(e) => void save({ aiFallbackModel: e.target.value })}
              >
                <option value="">(no fallback)</option>
                {s.ai.models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label}
                  </option>
                ))}
              </select>
            </Field>
          </div>

          <Field
            label="AI requests allowed per day"
            hint={`Used today: ${s.ai.usedToday}${
              s.ai.dailyBudget ? ` of ${s.ai.dailyBudget}` : " (no app limit)"
            }. Free models allow 20 a minute and 50 a day without purchased credits; every answer is cached, so re-reading a match costs nothing.`}
          >
            <input
              type="number"
              min={0}
              max={50}
              className="input w-28"
              value={s.ai.dailyBudget}
              onChange={(e) => void save({ aiDailyBudget: Number(e.target.value) })}
            />
          </Field>

          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={s.ai.webSearch}
              onChange={(e) => void save({ aiWebSearch: e.target.checked })}
              className="h-4 w-4 accent-[rgb(var(--gold))]"
            />
            Let the AI search the web (slower, often unsupported on free models)
          </label>

          <div className="flex flex-wrap items-center gap-2">
            <button className="btn" onClick={() => void checkQuota()}>
              Check remaining quota
            </button>
            {quota?.ok && quota.remaining !== null && quota.remaining !== undefined && (
              <span className="text-sm text-muted">
                {quota.remaining} free-model request(s) left today
                {quota.limit ? ` of ${quota.limit}` : ""}
              </span>
            )}
            {quota && !quota.ok && (
              <span className="text-sm text-muted">Could not read the quota.</span>
            )}
          </div>
        </div>
      </section>

      {/* -- live -- */}
      <section className="card p-4">
        <h2 className="mb-1 text-lead font-semibold">Live scores (optional)</h2>
        <p className="mb-3 text-sm text-muted">
          Free API-Football key, no card needed, from dashboard.api-football.com/register. Matches in
          your leagues then update while they are being played. About 100 requests a day on the free
          plan.
        </p>
        <div className="space-y-3">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={s.live.enabled}
              onChange={(e) => void save({ liveEnabled: e.target.checked })}
              className="h-4 w-4 accent-[rgb(var(--gold))]"
            />
            Enable live scores
          </label>
          <Field
            label="API-Football key"
            hint={
              s.live.configured
                ? "Configured. The key never leaves this machine except to fetch scores."
                : "Put LICER_API_FOOTBALL_KEY in .env, or paste one here."
            }
          >
            <div className="flex gap-2">
              <input
                type="password"
                className="input"
                placeholder={s.live.configured ? "Replace the stored key" : "API-Football key"}
                value={key}
                onChange={(e) => setKey(e.target.value)}
              />
              <button className="btn" disabled={!key} onClick={() => void saveKey("live")}>
                Save
              </button>
              <button
                className="btn"
                onClick={() => void testLive()}
                disabled={testingLive}
                title="Asks the provider what it can see right now, and how much of it is in your leagues."
              >
                {testingLive ? "Testing..." : "Test connection"}
              </button>
            </div>
          </Field>
          {!s.live.configured && (
            <p className="rounded-xl border border-gold/40 bg-surface-soft px-3 py-2 text-sm text-muted">
              <span className="font-semibold text-gold-ink">Live is switched off.</span>{" "}
              With no key the Live Scores page stays empty even when matches are
              playing, and it reports no error - so an empty page means &ldquo;not
              asking anyone&rdquo;, not &ldquo;nothing on&rdquo;.
            </p>
          )}
          {liveNote && (
            <p
              className={`rounded-xl border px-3 py-2 text-sm ${
                liveNoteOk
                  ? "border-gold/40 bg-surface-soft text-muted"
                  : "border-red/40 bg-red-soft text-red-ink"
              }`}
            >
              {liveNote}
            </p>
          )}
          {s.live.lastError && (
            <p className="rounded-xl border border-red/40 bg-red-soft px-3 py-2 text-sm text-red-ink">
              {s.live.lastError}
            </p>
          )}
        </div>
      </section>

      {/* -- defaults -- */}
      <section className="card p-4">
        <h2 className="mb-3 text-lead font-semibold">Defaults</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Lock automatically after (minutes idle, 0 = never)">
            <input
              type="number"
              min={0}
              max={240}
              className="input w-28"
              value={s.idleMinutes}
              onChange={(e) => void save({ idleMinutes: Number(e.target.value) })}
            />
          </Field>
          <Field label="Default stake when saving to History (0 = just track)">
            <input
              type="number"
              min={0}
              step="0.01"
              className="input w-36"
              value={s.defaultStake}
              onChange={(e) => void save({ defaultStake: Number(e.target.value) })}
            />
          </Field>
        </div>
      </section>

      {note && <p className="text-sm text-muted">{note}</p>}

      <p className="text-center text-micro text-faint">
        LiCeR-720+ &nbsp;|&nbsp; a second opinion and a record book. Predictions are statistical
        estimates, not guarantees.
      </p>
    </div>
  );
}
