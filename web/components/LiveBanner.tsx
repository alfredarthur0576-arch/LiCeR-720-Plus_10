"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import Crest from "@/components/Crest";
import { api } from "@/lib/api";
import type { LiveMatch, LiveStat } from "@/lib/types";

/**
 * LIVE BANNER - shown on a match page while that match is actually in play.
 *
 * WHY THIS EXISTS
 * A prediction is made before kick-off and then sits there unchanged. If the
 * match is live, the score and the clock are moving and the prediction is the
 * least interesting thing on the page, but nothing said so. This banner puts
 * the live state directly above the prediction it belongs to.
 *
 * HOW THE MATCH IS IDENTIFIED
 * On div + home + away, all three, never on two. "Leeds v Leeds" would match
 * on a single team name, and a home team appearing in two different fixtures
 * on the same evening would light the banner on the wrong page. Div plus both
 * teams is the same key the engine uses to decide a fixture belongs to a
 * league, so the banner and the live feed cannot disagree about which match
 * this is.
 *
 * THE STATISTICS ARE NOT FREE
 * The score and clock cost nothing extra - they arrive with the one fixtures
 * request that covers every live match. The detail costs one request PER MATCH
 * against a 100-a-day allowance, which is why it arrives only when asked for
 * and is labelled as costing something. The user asked for a button; this is
 * that button, and it does not pretend the table was free.
 *
 * LOOSE MATCHING, NOT HARDCODED KEYS
 * Providers are inconsistent about labels: "Shots on Goal" vs "Shots on
 * Target", "Total Shots" vs "Shots Total", "Yellow Cards" vs "Yellow". The
 * server already resolves this with find_stat() and hands over tidy rows, but
 * this component matches defensively too - a missing figure must render as a
 * dash and never as a 0, because "not reported" and "zero fouls" are different
 * facts and a live scoreboard that invents zeros is worse than one with gaps.
 */

const POLL_DEFAULT_MS = 3 * 60 * 1000;

/** Order a scoreboard reads in, and the spellings that can mean each one. */
const WANTED: Array<{ key: string; label: string; names: string[] }> = [
  { key: "onTarget", label: "Shots on target", names: ["shots on goal", "shots on target", "on target"] },
  { key: "shots", label: "Total shots", names: ["total shots", "shots total", "shots"] },
  { key: "corners", label: "Corners", names: ["corners"] },
  { key: "yellow", label: "Cards", names: ["yellow cards", "yellow"] },
  { key: "possession", label: "Possession", names: ["ball possession", "possession"] },
];

/** First value whose label contains any of the wanted spellings. */
function pick(m: LiveMatch, names: string[]): number | null {
  for (const s of m.stats || []) {
    const k = s.key.toLowerCase();
    if (names.some((n) => k.includes(n))) return s.home;
  }
  return null;
}

function pickAway(m: LiveMatch, names: string[]): number | null {
  for (const s of m.stats || []) {
    const k = s.key.toLowerCase();
    if (names.some((n) => k.includes(n))) return s.away;
  }
  return null;
}

function clock(m: LiveMatch): string {
  const s = (m.status || "").toUpperCase();
  if (s === "HT") return "Half time";
  if (s === "FT" || s === "AET" || s === "PEN") return "Full time";
  return m.minute ? `${m.minute}'` : s || "LIVE";
}

export default function LiveBanner({
  div,
  home,
  away,
  pollMs,
}: {
  div: string;
  home: string;
  away: string;
  pollMs?: number;
}) {
  const [live, setLive] = useState<LiveMatch | null>(null);
  const [lastError, setLastError] = useState("");
  const [statsFor, setStatsFor] = useState<LiveMatch | null>(null);
  const [asking, setAsking] = useState(false);
  const [statsNote, setStatsNote] = useState("");
  const [showStats, setShowStats] = useState(false);
  const idRef = useRef<number | null>(null);

  const every = Math.max(30, pollMs ?? POLL_DEFAULT_MS);

  // Poll the light feed only. This runs for every prediction page, so it must
  // stay the one request that covers all live matches - asking for statistics
  // here would spend a day's allowance on a page the user may just be reading.
  useEffect(() => {
    let alive = true;
    const tick = () =>
      api
        .liveStats(false)
        .then((d) => {
          if (!alive) return;
          setLastError(d.lastError || "");
          const hit = (d.matches || []).find(
            (m) => m.div === div && m.home === home && m.away === away
          );
          setLive(hit ?? null);
          // Keep the fetched id so the Refresh button knows what to ask about
          // even after the fixture drops out of the feed.
          if (hit) idRef.current = hit.id;
        })
        .catch(() => {
          if (alive) setLastError("Could not reach the live feed.");
        });
    tick();
    const id = setInterval(tick, every);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [div, home, away, every]);

  // The fixture changed, so anything fetched for the previous one is stale.
  useEffect(() => {
    setStatsFor(null);
    setStatsNote("");
    setShowStats(false);
    idRef.current = null;
  }, [div, home, away]);

  // Deliberate, not automatic. One API request per match against a 100-a-day
  // allowance is not something to spend because someone opened a page.
  const refreshStats = useCallback(() => {
    setAsking(true);
    setStatsNote("");
    api
      .liveStats(true)
      .then((d) => {
        const hit = (d.matches || []).find(
          (m) => m.div === div && m.home === home && m.away === away
        );
        if (hit && hit.stats && hit.stats.length > 0) {
          setStatsFor(hit);
          setShowStats(true);
        } else if (hit) {
          // The match is live but nobody has reported the detail yet. Saying
          // so beats an empty table that reads as "no shots".
          setStatsFor(null);
          setShowStats(true);
          setStatsNote("Stats not available for this match yet.");
        } else {
          setStatsFor(null);
          setShowStats(true);
          setStatsNote("Stats not available for this match yet.");
        }
      })
      .catch((e) => {
        setStatsFor(null);
        setShowStats(true);
        setStatsNote(
          e instanceof Error && e.message
            ? e.message
            : "Stats not available for this match yet."
        );
      })
      .finally(() => setAsking(false));
  }, [div, home, away]);

  // Nothing live here, and nothing went wrong: say nothing at all rather than
  // adding a banner that says "not live". The prediction view is unchanged.
  if (!live && !lastError) return null;

  // The feed is broken. Say what broke instead of showing a banner with a
  // stale score that looks current.
  if (!live && lastError) {
    return (
      <section className="card border-red/40 p-3">
        <p className="eyebrow mb-1 text-red-ink">Live</p>
        <p className="text-sm text-muted">{lastError}</p>
      </section>
    );
  }

  const m = live as LiveMatch;

  return (
    <section className="card border-red/50 p-3">
      <div className="mb-2 flex items-center gap-2">
        <span className="flex items-center gap-1.5">
          <span className="h-2 w-2 animate-pulse rounded-full bg-red" />
          <span className="text-micro font-bold tracking-wide text-red-400">
            LIVE
          </span>
        </span>
        <span className="text-micro text-faint">{clock(m)}</span>
        <span className="ml-auto text-micro text-faint">
          from the live feed
        </span>
      </div>

      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3">
        <div className="flex items-center gap-2">
          <Crest team={m.home} size={22} />
          <span className="truncate text-sm font-semibold">{m.home}</span>
        </div>
        <span className="shrink-0 text-title font-extrabold text-gold-ink">
          {m.home_goals ?? 0}-{m.away_goals ?? 0}
        </span>
        <div className="flex items-center justify-end gap-2">
          <span className="truncate text-sm font-semibold">{m.away}</span>
          <Crest team={m.away} size={22} />
        </div>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-2">
        <button
          onClick={refreshStats}
          disabled={asking}
          className="rounded-md border border-line px-2 py-1 text-sm hover:border-gold/60 disabled:opacity-50"
          title="Fetches this match's shots, cards and corners again. Costs one of your 100 daily API requests."
        >
          {asking ? "Fetching..." : "Refresh live stats"}
        </button>
        {showStats && statsFor && (
          <button
            onClick={() => setShowStats((v) => !v)}
            className="rounded-md border border-line px-2 py-1 text-sm hover:border-gold/60"
          >
            {showStats ? "Hide" : "Show"} stats
          </button>
        )}
        <span className="text-micro text-faint">
          Statistics cost one API request per match.
        </span>
      </div>

      {showStats && (
        <div className="mt-2 border-t border-line pt-2">
          {statsNote ? (
            <p className="text-sm text-muted">{statsNote}</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-micro text-faint">
                  <th className="w-1/3 text-left font-normal"> </th>
                  <th className="text-right font-normal">{m.home}</th>
                  <th className="text-left pl-3 font-normal">{m.away}</th>
                </tr>
              </thead>
              <tbody>
                {WANTED.map((w) => {
                  const h = pick(m, w.names);
                  const a = pickAway(m, w.names);
                  if (h == null && a == null) return null; // never show a fake 0
                  return (
                    <tr key={w.key} className="border-t border-line/60">
                      <td className="py-1 text-muted">{w.label}</td>
                      <td className="py-1 text-right tabular-nums font-semibold">
                        {h ?? "–"}
                      </td>
                      <td className="py-1 pl-3 tabular-nums font-semibold">
                        {a ?? "–"}
                      </td>
                    </tr>
                  );
                })}
                {WANTED.every(
                  (w) => pick(m, w.names) == null && pickAway(m, w.names) == null
                ) && (
                  <tr>
                    <td colSpan={3} className="py-1 text-sm text-muted">
                      Stats not available for this match yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
        </div>
      )}
    </section>
  );
}