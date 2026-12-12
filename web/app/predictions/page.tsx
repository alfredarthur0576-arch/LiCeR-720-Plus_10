"use client";

import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

import AiPanel from "@/components/AiPanel";
import Crest from "@/components/Crest";
import LiveBanner from "@/components/LiveBanner";
import MatchPicker, { type Selection } from "@/components/MatchPicker";
import ProbBar from "@/components/ProbBar";
import { api, ApiError } from "@/lib/api";
import { num, odds, pct, shortDate, verdictText } from "@/lib/format";
import type { PredRow, Prediction } from "@/lib/types";

/** Edge = model probability x odds - 1. Same definition as licer/markets.py. */
const edge = (prob: number, o: number) => (o > 1 ? prob * o - 1 : null);

function edgeTone(e: number) {
  return e >= 0.05 ? "green" : e >= -0.03 ? "gold" : "red";
}

function Stat({ value, caption }: { value: React.ReactNode; caption: string }) {
  return (
    <div className="flex-1 rounded-xl2 bg-panel-2 px-3 py-2 text-center">
      <div className="text-lead font-bold text-gold-ink">{value}</div>
      <div className="text-micro text-muted">{caption}</div>
    </div>
  );
}

function PredictionsInner() {
  const params = useSearchParams();
  const [sel, setSel] = useState<Selection>({
    div: params.get("div") ?? "",
    home: params.get("home") ?? "",
    away: params.get("away") ?? "",
    date: params.get("date") ?? "",
  });
  const [pred, setPred] = useState<Prediction | null>(null);
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [stake, setStake] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [status, setStatus] = useState("");
  // Poll rate for the live banner, read from Settings so this page and the
  // Dashboard refresh at the same pace instead of each picking its own.
  const [pollMs, setPollMs] = useState(3 * 60 * 1000);

  useEffect(() => {
    let alive = true;
    void api
      .settings()
      .then((s) => {
        if (alive) setPollMs(Math.max(1, s.live.pollMinutes || 3) * 60 * 1000);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  // Load whenever the selection changes. Cheap: the engine caches each league
  // model, and the whole call is well under a second.
  useEffect(() => {
    if (!sel.div || !sel.home || !sel.away || sel.home === sel.away) {
      setPred(null);
      return;
    }
    let alive = true;
    setBusy(true);
    setErr("");
    setTyped({});
    setStatus("");
    api
      .predict(sel.div, sel.home, sel.away, sel.date)
      .then((p) => {
        if (alive) setPred(p);
      })
      .catch((e) => {
        if (alive) setErr(e instanceof ApiError ? e.message : "Could not predict this match.");
      })
      .finally(() => {
        if (alive) setBusy(false);
      });
    return () => {
      alive = false;
    };
  }, [sel.div, sel.home, sel.away, sel.date]);

  // Keep the URL in step so the page can be linked to or reloaded.
  useEffect(() => {
    if (!sel.div || !sel.home || !sel.away) return;
    const q = new URLSearchParams({ div: sel.div, home: sel.home, away: sel.away });
    if (sel.date) q.set("date", sel.date);
    window.history.replaceState(null, "", `/predictions?${q}`);
  }, [sel]);

  const rows = useMemo(() => pred?.rows ?? [], [pred]);

  const [selected, setSelected] = useState<Set<string>>(new Set());

  const toggle = (k: string) =>
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(k) ? next.delete(k) : next.add(k);
      return next;
    });

  const grouped = useMemo(() => {
    const out: Array<{ group: string; rows: PredRow[] }> = [];
    for (const r of rows) {
      const last = out[out.length - 1];
      if (last && last.group === r.group) last.rows.push(r);
      else out.push({ group: r.group, rows: [r] });
    }
    return out;
  }, [rows]);

  const resultRows = rows.filter((r) => r.group === "Match Result");
  const best = resultRows.length
    ? resultRows.reduce((a, b) => (a.prob > b.prob ? a : b))
    : null;

  const saveSelected = useCallback(
    async (onlyTyped: boolean) => {
      if (!pred) return;
      const picks = rows.filter((r) => {
        if (r.group === "Correct Score") return false;
        const v = parseFloat(typed[`${r.group}|${r.label}`] || "");
        return onlyTyped ? v > 1 : selected.has(`${r.group}|${r.label}`);
      });
      if (!picks.length) {
        setStatus(
          onlyTyped ? "No odds typed yet." : "Tick some rows first, or use the odds button."
        );
        return;
      }
      setStatus(`Saving ${picks.length} selection(s)...`);
      let n = 0;
      for (const r of picks) {
        const v = parseFloat(typed[`${r.group}|${r.label}`] || "");
        try {
          await api.addBet({
            div: pred.div,
            league: pred.league,
            home: pred.home,
            away: pred.away,
            matchDate: sel.date,
            code: r.code,
            group: r.group,
            selection: r.sel,
            label: r.label,
            prob: r.prob,
            odds: v > 1 ? v : null,
            stake: parseFloat(stake) || 0,
          });
          n += 1;
        } catch {
          /* keep going, report at the end */
        }
      }
      setStatus(`Added ${n} selection(s) to History.`);
      setSelected(new Set());
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [pred, rows, typed, stake, sel.date, selected]
  );

  return (
    <div className="space-y-4">
      <div className="no-print">
        <MatchPicker value={sel} onChange={setSel} />
      </div>

      {err && (
        <p className="rounded-xl2 border border-red/40 bg-red-soft px-4 py-3 text-sm text-red-ink">
          {err}
        </p>
      )}

      {!pred && !err && (
        <p className="py-16 text-center text-sm text-muted">
          {busy ? "Working it out..." : "Pick a league and two teams above."}
        </p>
      )}

      {pred && (
        <>
          {/* -- header -- */}
          <section className="card p-4">
            <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3">
              <div className="flex flex-col items-center gap-1.5">
                <Crest team={pred.home} size={64} />
                <span className="text-center text-title font-bold">{pred.home}</span>
              </div>
              <span className="text-title font-extrabold text-gold-ink">VS</span>
              <div className="flex flex-col items-center gap-1.5">
                <Crest team={pred.away} size={64} />
                <span className="text-center text-title font-bold">{pred.away}</span>
              </div>
            </div>
            <p className="mt-2 text-center text-sm text-muted">
              {pred.league}
              {sel.date ? `  |  ${shortDate(sel.date)}` : ""}
            </p>

            <div className="mt-4 flex flex-wrap gap-2">
              <Stat value={`${num(pred.lam_h)} - ${num(pred.lam_a)}`} caption="Expected goals" />
              <Stat
                value={`${pred.top_scores[0]?.[0] ?? "-"}  (${pct(pred.top_scores[0]?.[1])})`}
                caption="Most likely score"
              />
              {/* Corners and cards are only shown when the league's files carry
                  those columns. Denmark and Switzerland do not, and the engine
                  sends null rather than a number it cannot stand behind. */}
              {pred.exp_corners != null && (
                <Stat value={num(pred.exp_corners, 1)} caption="Expected corners" />
              )}
              {pred.exp_cards != null && (
                <Stat value={num(pred.exp_cards, 1)} caption="Expected cards" />
              )}
              <Stat value={pred.confidence} caption="Data confidence" />
            </div>

            {(pred.confidence === "Low" || !pred.known_home || !pred.known_away) && (
              <p className="mt-3 rounded-xl border border-gold/40 bg-gold-soft px-3 py-2 text-sm text-gold-ink">
                One of these teams has very little match data (a newly promoted side, for
                example), so treat this prediction with extra caution.
              </p>
            )}
          </section>

          {/* Live state, directly above the prediction it belongs to. Renders
              nothing at all when this match is not in play, so the prediction
              view is unchanged on an ordinary day. */}
          <LiveBanner
            div={sel.div}
            home={pred.home}
            away={pred.away}
            pollMs={pollMs}
          />

          <AiPanel div={sel.div} home={sel.home} away={sel.away} matchDate={sel.date} />

          {/* -- result -- */}
          <section className="card p-4">
            <h2 className="mb-3 text-lead font-semibold">Match result</h2>
            <div className="space-y-2">
              {resultRows.map((r) => (
                <div key={r.code + r.sel} className="flex items-center gap-3">
                  <span
                    className={`w-44 shrink-0 truncate text-sm ${r === best ? "font-extrabold text-gold-ink" : ""}`}
                  >
                    {r.label}
                  </span>
                  <ProbBar value={r.prob} label={r.label} />
                  <span className="w-20 shrink-0 text-right text-sm text-muted">
                    fair {odds(r.prob)}
                  </span>
                </div>
              ))}
            </div>
            <p className="mt-3 text-sm text-muted">
              Type the odds SportyBet shows in the table below to compare them with the model and
              with the bookmaker&apos;s own view.
            </p>
          </section>

          {/* -- scorelines -- */}
          <section className="card p-4">
            <h2 className="mb-3 text-lead font-semibold">Most likely scorelines</h2>
            <div className="space-y-2">
              {pred.top_scores.map(([s, p]) => (
                <div key={s} className="flex items-center gap-3">
                  <span className="w-44 shrink-0 truncate text-sm font-mono">{s}</span>
                  <ProbBar value={p} label={`score ${s}`} />
                  <span className="w-20 shrink-0 text-right text-sm text-muted">fair {odds(p)}</span>
                </div>
              ))}
            </div>
          </section>

          {/* -- all markets -- */}
          <section className="card p-4">
            <h2 className="mb-1 text-lead font-semibold">All markets</h2>
            <p className="mb-3 rounded-xl border border-gold/40 bg-gold-soft px-3 py-2 text-sm text-gold-ink">
              Edge = model probability x your odds - 1. In tests on past matches, selections the
              model liked still lost money on average (see Model Check). Use this as a second
              opinion, not a signal.
            </p>

            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr>
                    <th className="th">Pick</th>
                    <th className="th text-right">Model %</th>
                    <th className="th text-right">Fair odds</th>
                    <th className="th text-right">Your odds</th>
                    <th className="th text-right">Edge</th>
                    <th className="th">Verdict</th>
                  </tr>
                </thead>
                <tbody>
                  {grouped.map((g) => (
                    <GroupRows
                      key={g.group}
                      group={g.group}
                      rows={g.rows}
                      typed={typed}
                      setTyped={setTyped}
                      selected={selected}
                      toggle={toggle}
                    />
                  ))}
                </tbody>
              </table>
            </div>

            <div className="no-print mt-4 flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-sm">
                <span className="text-muted">Stake per selection:</span>
                <input
                  className="input w-28"
                  inputMode="decimal"
                  placeholder="0 (just track)"
                  value={stake}
                  onChange={(e) => setStake(e.target.value)}
                />
              </label>
              <button className="btn btn-primary" onClick={() => void saveSelected(true)}>
                Add rows where I typed odds
              </button>
              <button className="btn" onClick={() => void saveSelected(false)}>
                Add ticked rows
              </button>
              {status && <span className="text-sm text-muted">{status}</span>}
            </div>
          </section>

          <p className="text-center text-micro text-faint">
            Probabilities are statistical estimates built on past results, not guarantees. Never
            stake money you cannot afford to lose.
          </p>
        </>
      )}
    </div>
  );
}

function GroupRows({
  group,
  rows,
  typed,
  setTyped,
  selected,
  toggle,
}: {
  group: string;
  rows: PredRow[];
  typed: Record<string, string>;
  setTyped: (fn: (prev: Record<string, string>) => Record<string, string>) => void;
  selected: Set<string>;
  toggle: (k: string) => void;
}) {
  return (
    <>
      <tr>
        <td colSpan={6} className="eyebrow bg-gold-soft px-2.5 py-1.5 text-gold-ink">
          {group}
        </td>
      </tr>
      {rows.map((r) => {
        const k = `${r.group}|${r.label}`;
        const v = parseFloat(typed[k] || "");
        const e = edge(r.prob, v);
        const tone = e === null ? "text-muted" : edgeTone(e);
        return (
          <tr key={k} className="border-t border-border/50">
            <td className="td">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={selected.has(k)}
                  onChange={() => toggle(k)}
                  className="accent-[rgb(var(--gold))]"
                />
                <span className="truncate">{r.label}</span>
              </label>
            </td>
            <td className="td text-right font-mono font-bold">{pct(r.prob)}</td>
            <td className="td text-right font-mono">{odds(r.prob)}</td>
            <td className="td text-right">
              <input
                inputMode="decimal"
                placeholder="-"
                value={typed[k] || ""}
                onChange={(e) =>
                  setTyped((prev) => ({ ...prev, [k]: e.target.value }))
                }
                className="input w-24 py-1 text-right font-mono"
              />
            </td>
            <td className={`td text-right font-mono font-bold ${tone}`}>
              {e === null ? "" : `${(e * 100).toFixed(1)}%`}
            </td>
            <td className={`td text-sm ${tone}`}>{verdictText(e)}</td>
          </tr>
        );
      })}
    </>
  );
}

export default function PredictionsPage() {
  // useSearchParams needs a Suspense boundary or the static build bails out.
  return (
    <Suspense fallback={<p className="py-16 text-center text-sm text-muted">Loading...</p>}>
      <PredictionsInner />
    </Suspense>
  );
}
