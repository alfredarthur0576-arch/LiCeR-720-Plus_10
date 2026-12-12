"use client";

import { useCallback, useState } from "react";

import { api, ApiError } from "@/lib/api";
import type { BatchAi } from "@/lib/types";

/**
 * THE PICK SET - the AI's read on the whole day's picks at once.
 *
 * WHY THIS IS NOT THE SAME PANEL AS THE PREDICTIONS ONE
 * A single-match analysis explains one fixture's numbers. That is the wrong
 * question for a set of bets, because an accumulator pays only if EVERY leg
 * wins. Ten legs at 85% each is not 85%, and it is not even 85% to the tenth
 * power if any two of them move together. So this asks the things that only
 * exist at the level of the set:
 *
 *   correlation  - two shots markets in one match are not two bets
 *   blind spots  - what the model cannot see, which is most of what matters
 *   the maths    - what the combined probability really means, plainly
 *   concentration- leaning on one league or one market is not diversification
 *
 * THE PRICES IN THE TABLE ARE FAIR PRICES
 * They are 1/probability because no bookmaker feed is loaded, not because
 * anyone is offering them. The panel says so on the picks table too, because a
 * column of 1.15s next to the word "odds" is otherwise very easy to misread.
 */

const THRESHOLDS = [0.65, 0.7, 0.75, 0.8, 0.85];

/**
 * Markets worth naming explicitly.
 *
 * With no filter the picks come from the slips themselves, and the slips are
 * filled with the SHORTEST prices - Total Goals, Double Chance, Bookings.
 * Corners and Shots top out at roughly 79% and 67% confidence, so they never
 * clear an 80% cut and never win a leg. Naming them here pulls them straight
 * out of the candidate pool instead, which is the only way to see them at all.
 */
const MARKETS = [
  "Bookings",
  "Corners",
  "Shots",
  "Shots on Target",
  "Total Goals",
  "Double Chance",
  "Match Result",
  "Both Teams To Score",
];

function Field({ label, body }: { label: string; body?: string }) {
  if (!body) return null;
  return (
    <div>
      <p className="eyebrow mb-1">{label}</p>
      <p className="whitespace-pre-line text-sm text-muted">{body}</p>
    </div>
  );
}

export default function AiBatchPanel() {
  const [threshold, setThreshold] = useState(0.8);
  const [markets, setMarkets] = useState<string[]>([]);
  const [data, setData] = useState<BatchAi | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPicks, setShowPicks] = useState(false);

  const toggleMarket = useCallback((m: string) => {
    setMarkets((prev) =>
      prev.includes(m) ? prev.filter((x) => x !== m) : [...prev, m]
    );
  }, []);

  const run = useCallback(
    (force = false) => {
      setBusy(true);
      setErr("");
      api
        .aiBatch(threshold, markets, force)
        .then((d) => {
          setData(d);
        })
        .catch((e) =>
          setErr(
            e instanceof ApiError
              ? e.message
              : "Could not reach the AI service."
          )
        )
        .finally(() => setBusy(false));
    },
    [threshold, markets]
  );

  const p = data?.payload;

  return (
    <section className="card p-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lead font-semibold">The whole pick set</h2>
        <span className="text-micro text-faint">
          one request, not one per match
        </span>
      </div>

      <p className="mb-3 text-sm text-muted">
        Every pick at or above a confidence you choose, handed to the AI
        together rather than one match at a time. What matters about a set is not
        any single pick - it is whether the legs work against each other.
      </p>

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex gap-1">
          {THRESHOLDS.map((t) => (
            <button
              key={t}
              onClick={() => setThreshold(t)}
              aria-pressed={threshold === t}
              className={`rounded-md border px-2 py-1 text-sm ${
                threshold === t
                  ? "border-gold bg-gold-soft text-gold-ink"
                  : "border-line text-muted hover:border-gold/60"
              }`}
            >
              {Math.round(t * 100)}%
            </button>
          ))}
        </div>
        <button
          onClick={() => run(false)}
          disabled={busy}
          className="rounded-md border border-line px-2 py-1.5 text-sm hover:border-gold/60 disabled:opacity-50"
        >
          {busy ? "Thinking..." : "Analyse the set"}
        </button>
        {p && (
          <button
            onClick={() => run(true)}
            disabled={busy}
            className="rounded-md border border-line px-2 py-1.5 text-sm hover:border-gold/60 disabled:opacity-50"
            title="Asks again, ignoring the cached answer."
          >
            Ask again
          </button>
        )}
        {data && (
          <span className="text-micro text-faint">
            {data.count} pick{data.count === 1 ? "" : "s"} at{" "}
            {Math.round(data.threshold * 100)}%
            {data.cached ? " · from cache" : ""}
          </span>
        )}
      </div>

      <div className="mt-3 border-t border-line pt-3">
        <p className="eyebrow mb-1">Markets</p>
        <p className="mb-2 text-micro text-muted">
          {markets.length === 0 ? (
            <>
              Nothing ticked: the picks are the legs on today&apos;s slips, which
              are filled with the shortest prices.
            </>
          ) : (
            <>
              Ticked markets are pulled from every candidate leg instead, so
              Corners and Shots can be seen at all - they peak at about 79% and
              67% and never make it into a slip.
            </>
          )}
        </p>
        <div className="flex flex-wrap gap-1.5">
          {MARKETS.map((m) => (
            <button
              key={m}
              onClick={() => toggleMarket(m)}
              aria-pressed={markets.includes(m)}
              className={`rounded-md border px-2 py-1 text-xs ${
                markets.includes(m)
                  ? "border-gold bg-gold-soft text-gold-ink"
                  : "border-line text-muted hover:border-gold/60"
              }`}
            >
              {m}
            </button>
          ))}
          {markets.length > 0 && (
            <button
              onClick={() => setMarkets([])}
              className="rounded-md border border-line px-2 py-1 text-xs text-muted hover:border-gold/60"
            >
              clear
            </button>
          )}
        </div>
      </div>

      {err && (
        <p className="mt-3 rounded-xl border border-red/40 bg-red-soft px-3 py-2 text-sm text-red-ink">
          {err}
        </p>
      )}

      {data && !data.payload && data.message && (
        <p className="mt-3 rounded-xl border border-line bg-surface-soft px-3 py-2 text-sm text-muted">
          {data.message}
        </p>
      )}

      {p && (
        <div className="mt-4 space-y-3">
          <div className="rounded-xl border border-gold/40 bg-gold-soft px-3 py-2">
            <p className="text-sm font-semibold text-lead">{p.headline}</p>
          </div>
          <Field label="Correlation" body={p.correlation} />
          <Field label="What the model cannot see" body={p.blindSpots} />
          <Field label="The maths, plainly" body={p.theMaths} />
          <Field label="Concentration" body={p.concentration} />
          <Field label="Bottom line" body={p.bottomLine} />
          {p.model && (
            <p className="text-micro text-faint">answered by {p.model}</p>
          )}
        </div>
      )}

      {data && data.picks && data.picks.length > 0 && (
        <div className="mt-4 border-t border-line pt-3">
          <button
            onClick={() => setShowPicks((v) => !v)}
            className="text-sm text-muted underline hover:text-lead"
          >
            {showPicks ? "Hide" : "Show"} the {data.picks.length} picks sent
          </button>
          {showPicks && (
            <>
              <p className="mt-2 text-micro text-muted">
                Prices below are the model&apos;s own fair prices (1 ÷
                probability), not bookmaker offers - no bookmaker feed is
                loaded.
              </p>
              <div className="mt-2 overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-micro text-faint">
                      <th className="text-left font-normal">League</th>
                      <th className="text-left font-normal">Match</th>
                      <th className="text-left font-normal">Pick</th>
                      <th className="text-right font-normal">Fair</th>
                      <th className="text-right font-normal">Model</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.picks.map((k, i) => (
                      <tr key={i} className="border-t border-line/60">
                        <td className="py-1 pr-3 text-muted">{k.league}</td>
                        <td className="py-1 pr-3">
                          {k.home} v {k.away}
                        </td>
                        <td className="py-1 pr-3 text-muted">
                          {k.selection} · {k.market}
                        </td>
                        <td className="py-1 text-right tabular-nums">
                          {k.odds.toFixed(2)}
                        </td>
                        <td className="py-1 text-right tabular-nums font-semibold">
                          {(k.modelProbability * 100).toFixed(0)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {data.shown != null && data.shown < data.count && (
                <p className="mt-2 text-micro text-muted">
                  Showing the {data.shown} most confident of {data.count}.
                </p>
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
}