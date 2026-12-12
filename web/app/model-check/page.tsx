"use client";

import { useState } from "react";

import { api, ApiError } from "@/lib/api";
import { money, pct } from "@/lib/format";
import type { BacktestResult } from "@/lib/types";

/**
 * Replays the model on real past matches. This page exists to be honest: it is
 * the app's own check on itself, and it is why the warnings elsewhere in the
 * product are as strong as they are. Nothing here is flattering by default.
 */
export default function ModelCheckPage() {
  const [res, setRes] = useState<BacktestResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [div, setDiv] = useState("");

  const run = async (d: string) => {
    setBusy(true);
    setErr("");
    setRes(null);
    try {
      setRes(await api.modelCheck(d));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "The backtest failed.");
    } finally {
      setBusy(false);
    }
  };

  const x = (res?.x12 ?? {}) as Record<string, number>;
  const value = (res?.value_x12 ?? {}) as Record<string, { bets: number; won: number; profit: number; roi: number }>;

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-display font-bold tracking-tight">Model Check</h1>
          <p className="max-w-2xl text-sm text-muted">
            Replays the model against real past matches, using only games played before each one.
            Every prediction on this app depends on this page being read.
          </p>
        </div>
        <div className="no-print flex items-end gap-2">
          <select className="input w-auto" value={div} onChange={(e) => setDiv(e.target.value)}>
            <option value="">All leagues</option>
            <option value="E0">Premier League</option>
            <option value="SP1">La Liga</option>
            <option value="I1">Serie A</option>
            <option value="D1">Bundesliga</option>
            <option value="F1">Ligue 1</option>
          </select>
          <button className="btn btn-primary" disabled={busy} onClick={() => void run(div)}>
            {busy ? "Replaying..." : "Run the backtest"}
          </button>
        </div>
      </header>

      {busy && (
        <p className="rounded-xl2 border border-gold/40 bg-gold-soft px-4 py-3 text-sm text-gold-ink">
          This replays thousands of matches, refitting the ratings as it goes. It takes a minute or
          two, and the engine stays usable in the other tab while it runs.
        </p>
      )}

      {err && (
        <p className="rounded-xl2 border border-red/40 bg-red-soft px-4 py-3 text-sm text-red-ink">
          {err}
        </p>
      )}

      {!res && !busy && !err && (
        <p className="py-16 text-center text-sm text-muted">
          Run it to see how the model has actually performed.
        </p>
      )}

      {res && (
        <>
          <section className="card p-4">
            <h2 className="mb-3 text-lead font-semibold">In plain English</h2>
            <ul className="space-y-1.5">
              {(res.plainEnglish ?? []).map((line, i) => (
                <li key={i} className="flex gap-2 text-sm leading-relaxed">
                  <span className="shrink-0 font-extrabold text-gold-ink">•</span>
                  {line}
                </li>
              ))}
            </ul>
          </section>

          <section className="card p-4">
            <h2 className="mb-3 text-lead font-semibold">Model vs the bookmakers' favourite</h2>
            <div className="grid gap-3 sm:grid-cols-3">
              <Metric
                label="Matches tested"
                value={String(res.matches ?? 0)}
              />
              <Metric
                label="Model accuracy"
                value={x.model_accuracy !== undefined ? pct(x.model_accuracy) : "-"}
              />
              <Metric
                label="Bookmaker accuracy"
                value={x.market_accuracy !== undefined ? pct(x.market_accuracy) : "-"}
                muted
              />
            </div>
            {x.model_accuracy !== undefined && x.market_accuracy !== undefined && (
              <p
                className={`mt-3 rounded-xl border px-3 py-2 text-sm ${
                  x.model_accuracy >= x.market_accuracy
                    ? "border-green/40 bg-green-soft text-green-ink"
                    : "border-gold/40 bg-gold-soft text-gold-ink"
                }`}
              >
                {x.model_accuracy >= x.market_accuracy
                  ? "The model picked the right result at least as often as the bookmakers did on this sample."
                  : "The bookmakers' favourite was right more often than the model on this sample. That is the normal result and worth keeping in mind."}
              </p>
            )}
          </section>

          {x.model_logloss !== undefined && (
            <section className="card p-4">
              <h2 className="mb-3 text-lead font-semibold">Probability quality (log loss)</h2>
              <p className="mb-3 text-sm text-muted">
                Lower is better. This measures how good the probabilities are, not just how often
                the right answer comes up.
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <Metric label="Model" value={x.model_logloss.toFixed(4)} />
                <Metric label="Bookmakers" value={(x.market_logloss ?? 0).toFixed(4)} muted />
              </div>
            </section>
          )}

          {Object.keys(value).length > 0 && (
            <section className="card p-4">
              <h2 className="mb-1 text-lead font-semibold">Would betting the &quot;value&quot; picks have made money?</h2>
              <p className="mb-3 text-sm text-muted">
                Simulated on the bookmakers&apos; own prices. Flat 1 unit per selection.
              </p>
              <table className="w-full">
                <thead>
                  <tr>
                    <th className="th text-right">Edge needed</th>
                    <th className="th text-right">Bets</th>
                    <th className="th text-right">Won</th>
                    <th className="th text-right">Profit</th>
                    <th className="th text-right">ROI</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(value)
                    .sort(([a], [b]) => parseFloat(a) - parseFloat(b))
                    .map(([k, v]) => (
                      <tr key={k} className="border-t border-border/50">
                        <td className="td text-right font-mono">{pct(parseFloat(k), 0)}</td>
                        <td className="td text-right font-mono">{v.bets}</td>
                        <td className="td text-right font-mono">{v.won}</td>
                        <td
                          className={`td text-right font-mono font-bold ${
                            v.profit > 0 ? "text-green-ink" : v.profit < 0 ? "text-red-ink" : "text-faint"
                          }`}
                        >
                          {money(v.profit)}
                        </td>
                        <td
                          className={`td text-right font-mono font-bold ${
                            v.roi > 0 ? "text-green-ink" : v.roi < 0 ? "text-red-ink" : "text-faint"
                          }`}
                        >
                          {v.roi.toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </section>
          )}

          <p className="text-center text-micro text-faint">
            Corners and cards are noisier than goals and are tested separately in the engine&apos;s
            own output. Treat them as lower confidence.
          </p>
        </>
      )}
    </div>
  );
}

function Metric({ label, value, muted }: { label: string; value: string; muted?: boolean }) {
  return (
    <div className="rounded-xl2 bg-panel-2 px-4 py-3 text-center">
      <div className={`text-title font-bold ${muted ? "text-muted" : "text-gold-ink"}`}>{value}</div>
      <div className="text-micro text-muted">{label}</div>
    </div>
  );
}
