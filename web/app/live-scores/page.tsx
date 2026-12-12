"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { LiveMatch, LiveStat, LiveStats } from "@/lib/types";
import Crest from "@/components/Crest";
import LeagueLogo from "@/components/LeagueLogo";

/**
 * LIVE SCORES - the matches in play right now, with their statistics.
 *
 * WHAT MOVES AND HOW OFTEN
 * The scoreline and clock come from one request that covers every live match at
 * once, and the page refreshes on the interval in Settings. The DETAIL - shots,
 * shots on target, corners, cards, possession, offsides - is a separate request
 * PER MATCH, and the free API plan allows 100 requests a day.
 *
 * That budget is the whole design. Polling the detail every three minutes would
 * spend a day's allowance on the scoreline alone: six live matches at 20 polls
 * an hour is 120 requests an hour. So the server fetches the detail once per
 * stage - at half-time and again at full-time - and serves it from a cache in
 * between. On a free key the clock and score are live and the statistics settle
 * twice a match. Refreshing them by hand is available and says so.
 *
 * OFFSIDES ARE SHOWN HERE AND NOT PREDICTED ANYWHERE ELSE
 * This provider reports offsides in play. No historical file carries the column,
 * which is why there is no offsides market in the model: a live number and a
 * modelled market are different things, and only one of them can be honest.
 *
 * A DASH IS NOT A ZERO
 * Where the provider did not report a figure the row shows a dash. Turning that
 * into a 0 would claim the provider measured zero fouls when it measured
 * nothing, and a live scoreboard that invents zeros is worse than one with gaps.
 */

const POLL_DEFAULT_MS = 3 * 60 * 1000;

function StatusPill({ m }: { m: LiveMatch }) {
  const s = (m.status || "").toUpperCase();
  const done = s === "FT" || s === "AET" || s === "PEN";
  const half = s === "HT";
  return (
    <span
      className={`rounded px-1.5 py-0.5 text-[10px] font-bold tracking-wide ${
        done
          ? "bg-surface-soft text-muted"
          : half
          ? "bg-gold/20 text-gold-ink"
          : "bg-red-500/20 text-red-400"
      }`}
      title={s}
    >
      {half ? "HT" : done ? "FT" : s ? `${m.minute ?? ""}'` : "LIVE"}
    </span>
  );
}

/** One statistic as two bars meeting in the middle, the usual live look. */
function StatRow({ s }: { s: LiveStat }) {
  const h = s.home;
  const a = s.away;
  const known = h != null || a != null;
  const total = (h ?? 0) + (a ?? 0);
  // Possession is a percentage of the whole; counts are a share of the two.
  const hShare = known && total > 0 ? ((h ?? 0) / total) * 100 : 50;

  return (
    <div className="flex items-center gap-2 text-xs">
      <span className="w-9 shrink-0 text-right tabular-nums text-lead">
        {h ?? "–"}
      </span>
      <span className="relative h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-surface-soft">
        <span
          className="absolute inset-y-0 left-0 rounded-full bg-gold/70"
          style={{ width: `${hShare}%` }}
        />
        <span className="absolute inset-y-0 left-1/2 w-px bg-border" />
      </span>
      <span className="w-9 shrink-0 tabular-nums text-lead">{a ?? "–"}</span>
      <span className="w-24 shrink-0 truncate text-muted">{s.label}</span>
    </div>
  );
}

function LiveCard({ m }: { m: LiveMatch }) {
  const stats = m.stats || [];
  return (
    <div className="rounded-xl border border-line bg-panel p-3">
      <div className="flex items-center gap-2">
        <LeagueLogo div={m.div} height={10} maxWidth={40} />
        <span className="min-w-0 flex-1 truncate text-xs text-muted">
          {m.competition || m.div}
        </span>
        <StatusPill m={m} />
      </div>

      <div className="mt-2 flex items-center gap-2">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <Crest team={m.home} size={22} />
          <span className="truncate text-sm text-lead">{m.home}</span>
        </div>
        <span className="shrink-0 text-lg font-bold tabular-nums text-gold">
          {m.home_goals ?? 0}–{m.away_goals ?? 0}
        </span>
        <div className="flex min-w-0 flex-1 items-center justify-end gap-2">
          <span className="truncate text-sm text-lead">{m.away}</span>
          <Crest team={m.away} size={22} />
        </div>
      </div>

      {stats.length > 0 ? (
        <div className="mt-3 space-y-1.5 border-t border-line pt-2.5">
          {stats.map((s) => (
            <StatRow key={s.key} s={s} />
          ))}
        </div>
      ) : (
        <p className="mt-3 border-t border-line pt-2.5 text-[11px] text-faint">
          No statistics reported yet for this match.
        </p>
      )}
    </div>
  );
}

export default function LiveScores() {
  const [data, setData] = useState<LiveStats | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [pollMs, setPollMs] = useState(POLL_DEFAULT_MS);

  // Whether a live API key is present, and whether we have found out yet.
  //
  // This is deliberately a three-state and deliberately NOT cleared by load().
  // It used to be a plain boolean set by two different effects, which raced:
  // /api/live/stats answers 200 with an empty list when there is no key, so the
  // data load would set the flag back to false and wipe out the warning the
  // settings call had just raised. The page then said "Nothing in play", which
  // reads as "no match is live" rather than "live is switched off" - so a
  // missing key looked exactly like a quiet Friday. The settings call is the
  // only thing allowed to decide this.
  const [keyState, setKeyState] = useState<"unknown" | "ok" | "missing">(
    "unknown"
  );
  const noKey = keyState === "missing";

  const load = useCallback((refresh = false) => {
    setBusy(true);
    api
      .liveStats(refresh)
      .then((d) => {
        setData(d);
        setErr("");
      })
      .catch((e) =>
        setErr(e instanceof ApiError ? e.message : "Could not reach the live feed.")
      )
      .finally(() => setBusy(false));
  }, []);

  // Backfill finished matches for a day the poll never watched end.
  //
  // The live poll only records a result when it SEES a fixture change to FT, so
  // anything that finished before an API key was configured is never recorded
  // on its own. This asks the provider what happened instead - one request for
  // the whole day. Safe to press twice: matches already written are skipped.
  const [backfillNote, setBackfillNote] = useState("");
  const backfill = useCallback(async () => {
    setBusy(true);
    setBackfillNote("");
    try {
      setBackfillNote(
        (await api.liveBackfill(new Date().toISOString().slice(0, 10))).message
      );
      load(false);
    } catch (e) {
      setBackfillNote(
        e instanceof ApiError ? e.message : "Could not fetch that day's results."
      );
    } finally {
      setBusy(false);
    }
  }, [load]);

  useEffect(() => {
    api
      .settings()
      .then((s) => {
        setPollMs(Math.max(1, s.live.pollMinutes || 3) * 60 * 1000);
        setKeyState(s.live.configured ? "ok" : "missing");
      })
      .catch(() => {
        // Leave it "unknown" rather than guessing. An unanswered question is not
        // evidence that the key is missing.
      });
  }, []);

  useEffect(() => {
    load(false);
    const t = setInterval(() => load(false), pollMs);
    return () => clearInterval(t);
  }, [load, pollMs]);

  const matches = data?.matches || [];

  return (
    <div className="space-y-4">
      <section className="card p-4">
        <h1 className="text-lg font-semibold text-lead">Live Scores</h1>
        <p className="mt-1 text-sm text-muted">
          Matches in play, with shots, shots on target, corners, cards,
          possession and offsides as they are reported.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            onClick={() => load(false)}
            className="rounded-md border border-line px-2 py-1.5 text-sm hover:border-gold/60"
          >
            {busy ? "Loading..." : "Refresh"}
          </button>
          <button
            onClick={() => load(true)}
            className="rounded-md border border-line px-2 py-1.5 text-sm hover:border-gold/60"
            title="Fetches every live match's statistics again. Costs one of your 100 daily API requests per match."
          >
            Refresh statistics
          </button>
          <button
            onClick={() => void backfill()}
            disabled={busy}
            className="rounded-md border border-line px-2 py-1.5 text-sm hover:border-gold/60 disabled:opacity-50"
            title="Records the results of matches that have already finished today. One API request for the whole day."
          >
            Record today's finished matches
          </button>
          {data && (
            <span className="text-xs text-muted">
              {data.fetched} fetched, {data.cached} from cache
            </span>
          )}
          {data?.lastChecked ? (
            <span className="text-xs text-faint">
              checked {data.lastChecked}
            </span>
          ) : null}
        </div>
        <p className="mt-2 text-[11px] text-faint">
          The free API plan allows 100 requests a day. The scoreline and clock
          cost one request for every live match at once, but the detail costs one
          per match, so it is fetched once at half-time and once at full-time and
          reused in between. &ldquo;Refresh statistics&rdquo; spends that
          allowance.
        </p>
        {backfillNote && (
          <p className="mt-2 rounded-lg bg-surface-soft px-3 py-2 text-sm text-muted">
            {backfillNote}
          </p>
        )}
      </section>

      {data?.lastError && (
        <section className="card p-4">
          <p className="text-sm text-muted">{data.lastError}</p>
        </section>
      )}

      {noKey && (
        <section className="card border-gold/40 p-4">
          <h2 className="mb-1 font-semibold text-lead">
            Live scores are switched off
          </h2>
          <p className="text-sm text-muted">
            No API key is set, so this page is not asking anyone for anything.
            That is why it stays empty even when there is a match in play - it is
            not that nothing is live, it is that nothing is being asked.
          </p>
          <p className="mt-2 text-sm text-muted">
            Live scores and statistics need a free key from API-Football. Paste
            one into Settings &rarr; Live; it stays on this computer.
          </p>
          <p className="mt-2 rounded-lg bg-surface-soft px-3 py-2 text-sm text-gold">
            dashboard.api-football.com/register
          </p>
        </section>
      )}

      {err && (
        <section className="card p-4">
          <p className="text-sm text-muted">{err}</p>
        </section>
      )}

      {keyState === "unknown" && !err && (
        <section className="card p-4">
          <h2 className="mb-1 font-semibold text-lead">Checking</h2>
          <p className="text-sm text-muted">
            Working out whether live scores are switched on.
          </p>
        </section>
      )}

      {/* Only once a key is confirmed present does an empty list mean what it
          says. Before that it could equally mean nobody was asked. */}
      {data && keyState === "ok" && !err && matches.length === 0 && (
        <section className="card p-4">
          <h2 className="mb-1 font-semibold text-lead">Nothing in play</h2>
          <p className="text-sm text-muted">
            The feed is working and no matches are live right now. The page
            checks every {Math.round(pollMs / 60000)} minute or so.
          </p>
          <p className="mt-2 text-sm text-muted">
            If a match you can see elsewhere is missing here, the provider has
            not flagged it as in play yet. That is normal in the first few
            minutes of a match.
          </p>
        </section>
      )}

      {matches.length > 0 && (
        <div className="grid gap-3 lg:grid-cols-2">
          {matches.map((m) => (
            <LiveCard key={m.id} m={m} />
          ))}
        </div>
      )}
    </div>
  );
}