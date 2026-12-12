"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";

import AiPanel from "@/components/AiPanel";
import Crest from "@/components/Crest";
import MatchPicker, { type Selection } from "@/components/MatchPicker";
import { api, ApiError } from "@/lib/api";
import { formTone, num, shortDate } from "@/lib/format";
import type { Analysis, Profile, RecentRow } from "@/lib/types";

const f = (v: number | null, d = 2, suffix = "") =>
  v === null || v === undefined ? "-" : `${v.toFixed(d)}${suffix}`;

type Metric = { label: string; home: string; away: string };

function AnalysisInner() {
  const params = useSearchParams();
  const [sel, setSel] = useState<Selection>({
    div: params.get("div") ?? "",
    home: params.get("home") ?? "",
    away: "",
    date: "",
  });
  const [data, setData] = useState<Analysis | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!sel.div || !sel.home || !sel.away || sel.home === sel.away) {
      setData(null);
      return;
    }
    let alive = true;
    setBusy(true);
    setErr("");
    api
      .analysis(sel.div, sel.home, sel.away)
      .then(setData)
      .catch((e) =>
        setErr(e instanceof ApiError ? e.message : "Could not compare these teams.")
      )
      .finally(() => alive && setBusy(false));
    return () => {
      alive = false;
    };
  }, [sel.div, sel.home, sel.away]);

  useEffect(() => {
    if (!sel.div || !sel.home || !sel.away) return;
    const q = new URLSearchParams({ div: sel.div, home: sel.home, away: sel.away });
    window.history.replaceState(null, "", `/analysis?${q}`);
  }, [sel]);

  if (!sel.home) {
    return (
      <div className="space-y-4">
        <MatchPicker value={sel} onChange={setSel} />
        <p className="py-16 text-center text-sm text-muted">
          Pick a league and two teams above to compare them.
        </p>
      </div>
    );
  }

  // Only one team picked so far: a pick for the away side is still needed.
  if (!sel.away) {
    return (
      <div className="space-y-4">
        <MatchPicker value={sel} onChange={setSel} />
        <p className="py-16 text-center text-sm text-muted">
          Now pick the team to compare {sel.home} against.
        </p>
      </div>
    );
  }

  const ph = data?.profiles.home;
  const pa = data?.profiles.away;
  const rh = data?.ratings?.[sel.home];
  const ra = data?.ratings?.[sel.away];

  const metrics: Metric[] =
    ph && pa
      ? [
          { label: "Record last 10 (W-D-L)", home: `${ph.w}-${ph.d}-${ph.l}`, away: `${pa.w}-${pa.d}-${pa.l}` },
          { label: "Goals scored per game", home: f(ph.gf), away: f(pa.gf) },
          { label: "Goals conceded per game", home: f(ph.ga), away: f(pa.ga) },
          { label: "Shots per game", home: f(ph.shots_for, 1), away: f(pa.shots_for, 1) },
          { label: "Shots on target per game", home: f(ph.sot_for, 1), away: f(pa.sot_for, 1) },
          { label: "Shots conceded per game", home: f(ph.shots_against, 1), away: f(pa.shots_against, 1) },
          { label: "Corners won per game", home: f(ph.corners_for, 1), away: f(pa.corners_for, 1) },
          { label: "Corners conceded per game", home: f(ph.corners_against, 1), away: f(pa.corners_against, 1) },
          { label: "Cards per game", home: f(ph.cards, 1), away: f(pa.cards, 1) },
          { label: "Both teams scored", home: f(ph.btts_pct, 0, "%"), away: f(pa.btts_pct, 0, "%") },
          { label: "Over 2.5 goals", home: f(ph.over25_pct, 0, "%"), away: f(pa.over25_pct, 0, "%") },
          { label: "Clean sheets", home: f(ph.clean_pct, 0, "%"), away: f(pa.clean_pct, 0, "%") },
          ...(ph.xg_for !== null || pa.xg_for !== null
            ? [
                { label: "xG for per game", home: f(ph.xg_for), away: f(pa.xg_for) },
                { label: "xG against per game", home: f(ph.xg_against), away: f(pa.xg_against) },
              ]
            : []),
          {
            label: "Attack rating (1.00 = average)",
            home: rh ? rh.attack.toFixed(2) : "-",
            away: ra ? ra.attack.toFixed(2) : "-",
          },
          {
            label: "Defence rating (higher = better)",
            home: rh ? rh.defence.toFixed(2) : "-",
            away: ra ? ra.defence.toFixed(2) : "-",
          },
          {
            label: "Matches in the model's data",
            home: String(rh?.played ?? 0),
            away: String(ra?.played ?? 0),
          },
        ]
      : [];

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

      {data && (
        <>
          <section className="card p-4">
            <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3">
              <div className="flex flex-col items-center gap-1.5">
                <Crest team={sel.home} size={56} />
                <span className="text-lead font-bold">{sel.home}</span>
              </div>
              <span className="text-lead font-extrabold text-gold-ink">VS</span>
              <div className="flex flex-col items-center gap-1.5">
                <Crest team={sel.away} size={56} />
                <span className="text-lead font-bold">{sel.away}</span>
              </div>
            </div>
            <p className="mt-2 text-center text-sm text-muted">
              {data.league} &nbsp;|&nbsp; averages over each team&apos;s last 10 loaded matches
            </p>
            <div className="mt-3 flex items-center justify-center gap-4">
              <FormStrip form={ph?.form || ""} />
              <span className="text-micro text-faint">last 5</span>
              <FormStrip form={pa?.form || ""} />
            </div>
          </section>

          <AiPanel div={sel.div} home={sel.home} away={sel.away} matchDate={sel.date} />

          <section className="card p-4">
            <h2 className="mb-3 text-lead font-semibold">Head to head comparison</h2>
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr>
                    <th className="th">Metric</th>
                    <th className="th text-right">{sel.home}</th>
                    <th className="th text-right">{sel.away}</th>
                  </tr>
                </thead>
                <tbody>
                  {metrics.map((m) => (
                    <tr key={m.label} className="border-t border-border/50">
                      <td className="td text-muted">{m.label}</td>
                      <td className="td text-right font-mono font-bold">{m.home}</td>
                      <td className="td text-right font-mono font-bold">{m.away}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <div className="grid gap-4 lg:grid-cols-2">
            <RecentCard team={sel.home} rows={data.recent.home} />
            <RecentCard team={sel.away} rows={data.recent.away} />
          </div>

          <section className="card p-4">
            <h2 className="mb-3 text-lead font-semibold">Previous meetings (in the loaded data)</h2>
            {data.h2h.length ? (
              <table className="w-full">
                <thead>
                  <tr>
                    <th className="th">Date</th>
                    <th className="th text-right">Home</th>
                    <th className="th text-center">Score</th>
                    <th className="th">Away</th>
                  </tr>
                </thead>
                <tbody>
                  {data.h2h.map((h, i) => (
                    <tr key={i} className="border-t border-border/50">
                      <td className="td text-muted">{shortDate(h.date)}</td>
                      <td className="td text-right">
                        <span className="inline-flex items-center gap-2">
                          {h.home}
                          <Crest team={h.home} size={18} />
                        </span>
                      </td>
                      <td className="td text-center font-mono font-bold text-gold-ink">
                        {h.score}
                      </td>
                      <td className="td">
                        <span className="inline-flex items-center gap-2">
                          <Crest team={h.away} size={18} />
                          {h.away}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-muted">
                These two teams have not met in the loaded seasons.
              </p>
            )}
          </section>
        </>
      )}

      {!data && !err && sel.away && (
        <p className="py-16 text-center text-sm text-muted">
          {busy ? "Comparing..." : "No data for this matchup."}
        </p>
      )}
    </div>
  );
}

function FormStrip({ form }: { form: string }) {
  if (!form) return <span className="text-muted">-</span>;
  return (
    <span className="font-mono text-sm font-extrabold">
      {form
        .split("")
        .slice(-5)
        .map((c, i) => (
          <span key={i} className={formTone(c)}>
            {c}
          </span>
        ))}
    </span>
  );
}

function RecentCard({ team, rows }: { team: string; rows: RecentRow[] }) {
  return (
    <section className="card p-4">
      <h2 className="mb-3 text-lead font-semibold">{team} — recent matches</h2>
      {rows.length ? (
        <table className="w-full">
          <thead>
            <tr>
              <th className="th">Date</th>
              <th className="th text-center">H/A</th>
              <th className="th">Opponent</th>
              <th className="th text-center">Score</th>
              <th className="th text-center">Res</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t border-border/50">
                <td className="td text-micro text-muted">{shortDate(r.date)}</td>
                <td className="td text-center text-muted">{r.venue}</td>
                <td className="td">
                  <span className="inline-flex items-center gap-2">
                    <Crest team={r.opp} size={18} />
                    <span className="truncate">{r.opp}</span>
                  </span>
                </td>
                <td className="td text-center font-mono font-bold">{r.score}</td>
                <td className={`td text-center font-mono font-extrabold ${formTone(r.res)}`}>
                  {r.res}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="text-sm text-muted">No recent matches in the loaded data.</p>
      )}
    </section>
  );
}

export default function AnalysisPage() {
  return (
    <Suspense fallback={<p className="py-16 text-center text-sm text-muted">Loading...</p>}>
      <AnalysisInner />
    </Suspense>
  );
}
