"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Scorecard, ScoredMatch, ScoredPick } from "@/lib/types";
import Crest from "@/components/Crest";
import LeagueLogo from "@/components/LeagueLogo";

/**
 * RESULTS & PICKS - every prediction the model made, marked against what happened.
 *
 * WALK-FORWARD, NOT LOOK-BACK
 * The model is refitted as of each match's own date, so it is scored using only
 * what was known before kick-off. Re-running today's model over a finished match
 * would mark a pick against an answer that was already in its training data,
 * which flatters it. These numbers are therefore usually lower than what the
 * live pages show.
 *
 * WHY THE HIT RATE IS NOT SIMPLY "TICKS DIVIDED BY PICKS"
 * Almost every market is a mutually exclusive, exhaustive set: Over and Under,
 * Yes and No, one of 1 / X / 2. Exactly one selection in each set wins, by
 * construction, so counting all of them returns 50% and measures nothing. The
 * hit rate therefore counts one pick per market - the one the model rated
 * highest. Every prediction is still listed and marked below; they are just not
 * all allowed to vote on the number.
 *
 * A green tick means the model was right. It does not mean the bet was worth
 * taking: the app's own backtests show prices the model liked still lost money
 * on average, because the bookmaker's price is sharper than the model.
 */

function pct(p: number | null): string {
  return p == null ? "-" : `${p.toFixed(1)}%`;
}

/** The mark, plus the word, so it is not read by shape alone. */
function Mark({ result }: { result: "Won" | "Lost" }) {
  const won = result === "Won";
  return (
    <span
      className={`inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
        won ? "bg-emerald-500/20 text-emerald-400" : "bg-red-500/20 text-red-400"
      }`}
      title={won ? "Won" : "Lost"}
      aria-label={won ? "Won" : "Lost"}
    >
      {won ? "✓" : "✗"}
    </span>
  );
}

function PickRow({ p }: { p: ScoredPick }) {
  return (
    <li className="flex items-center gap-2 rounded-lg bg-surface-soft px-2.5 py-1.5">
      <Mark result={p.result} />
      <span className="min-w-0 flex-1 truncate text-sm">
        <span className="text-muted">{p.group}</span>{" "}
        <span className="text-lead">{p.label}</span>
      </span>
      <span className="w-9 shrink-0 text-right text-xs tabular-nums text-muted">
        {p.prob != null ? `${(p.prob * 100).toFixed(0)}%` : "-"}
      </span>
    </li>
  );
}

function MatchCard({ m, open, onToggle }: {
  m: ScoredMatch;
  open: boolean;
  onToggle: () => void;
}) {
  const a = m.actual;

  return (
    <div className="rounded-xl border border-line bg-panel">
      <button
        className="flex w-full items-center gap-3 p-3 text-left"
        onClick={onToggle}
        aria-expanded={open}
      >
        <Crest team={m.home} size={26} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold text-lead">
            {m.home} <span className="text-muted">{m.score}</span> {m.away}
          </div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted">
            <LeagueLogo div={m.div} height={9} maxWidth={34} />
            <span>{m.date}</span>
            {m.halfTime ? <span>HT {m.halfTime}</span> : null}
            <span className="text-muted">
              {a.shots != null ? `${a.shots} shots` : null}
              {a.shots != null && a.onTarget != null ? ", " : null}
              {a.onTarget != null ? `${a.onTarget} on target` : null}
              {a.onTarget != null && a.bookings != null ? ", " : null}
              {a.bookings != null ? `${a.bookings} bookings` : null}
            </span>
          </div>
        </div>
        <div className="shrink-0 text-right text-xs">
          <div className="text-muted">picks</div>
          <div className="font-semibold text-gold">
            {m.won}/{m.won + m.lost}
          </div>
        </div>
        <span className="text-muted">{open ? "▾" : "▸"}</span>
      </button>

      {open && (
        <div className="border-t border-line px-3 pb-3 pt-2">
          <div className="mb-1.5 text-[11px] uppercase tracking-wide text-muted">
            {m.picks.length} prediction{m.picks.length === 1 ? "" : "s"} marked
            {"  ·  "}
            <span className="text-gold-ink">
              {m.won} of {m.won + m.lost} scored picks right
            </span>
            {m.skipped > 0 ? `  ·  ${m.skipped} not settleable` : null}
          </div>
          <ul className="space-y-1">
            {m.picks.map((p) => (
              <PickRow key={`${p.code}|${p.selection}`} p={p} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

export default function ResultsPicks() {
  const [card, setCard] = useState<Scorecard | null>(null);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [div, setDiv] = useState("");
  const [days, setDays] = useState(30);
  const [busy, setBusy] = useState(false);
  const [leagues, setLeagues] = useState<{ id: string; name: string }[]>([]);

  const load = useCallback(
    (d: string, n: number) => {
      setBusy(true);
      api
        .scorecard(d, n, 60)
        .then((d2) => {
          setCard(d2);
          setErr("");
        })
        .catch((e) =>
          setErr(
            e instanceof ApiError ? e.message : "Could not score the matches."
          )
        )
        .finally(() => setBusy(false));
    },
    []
  );

  useEffect(() => {
    load(div, days);
  }, [div, days, load]);

  useEffect(() => {
    api
      .leagues()
      .then((ls) => setLeagues(ls.map((l) => ({ id: l.div, name: l.name }))))
      .catch(() => setLeagues([]));
  }, []);

  const key = (m: ScoredMatch) => `${m.div}-${m.date}-${m.home}`;

  return (
    <div className="space-y-4">
      <section className="card p-4">
        <h1 className="text-lg font-semibold text-lead">Results &amp; Picks</h1>
        <p className="mt-1 text-sm text-muted">
          Every prediction the model made, marked against what actually
          happened. The model is refitted as of each match&apos;s own date, so it
          is scored only on what was known before kick-off.
        </p>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <select
            value={div}
            onChange={(e) => setDiv(e.target.value)}
            className="rounded-lg border border-line bg-surface-soft px-3 py-1.5 text-sm"
            aria-label="League"
          >
            <option value="">All leagues</option>
            {leagues.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </select>
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="rounded-lg border border-line bg-surface-soft px-3 py-1.5 text-sm"
            aria-label="How far back"
          >
            <option value={14}>Last 14 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
          </select>
          <button
            onClick={() => load(div, days)}
            className="rounded-md border border-line px-2 py-1.5 text-sm hover:border-gold/60"
          >
            {busy ? "Scoring..." : "Rescore"}
          </button>
        </div>
      </section>

      {err && (
        <section className="card p-4">
          <p className="text-sm text-muted">{err}</p>
        </section>
      )}

      {card && card.count === 0 && (
        <section className="card p-4">
          <h2 className="mb-1 font-semibold text-lead">Nothing to score yet</h2>
          <p className="text-sm text-muted">
            No finished matches in that window. Try a longer range or another
            league.
          </p>
        </section>
      )}

      {card && card.count > 0 && (
        <>
          <section className="card p-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Stat label="Matches" value={String(card.count)} />
              <Stat
                label="Hit rate"
                value={pct(card.hitRate)}
                sub={`${card.won}/${card.scoredPicks} picks`}
              />
              <Stat
                label="Best pick per match"
                value={pct(card.topPickRate)}
                sub="most confident only"
              />
              <Stat
                label="Predictions marked"
                value={card.listedPicks.toLocaleString()}
                sub={`${card.undecidable} not settleable`}
              />
            </div>
            <p className="mt-3 text-xs text-muted">{card.note}</p>
          </section>

          {card.byGroup.length > 0 && (
            <section className="card p-4">
              <h2 className="mb-2 font-semibold text-lead">By market</h2>
              {/* One column, not two. A fixed-width label plus a bar plus a
                  figure needs more room than half this card has, and at two
                  columns the rows wrapped over each other and the figures
                  landed on the wrong label. */}
              <div className="space-y-1">
                {card.byGroup.map((g) => (
                  <div key={g.group} className="flex items-center gap-2 text-sm">
                    <span className="w-36 shrink-0 truncate text-muted">
                      {g.group}
                    </span>
                    <span className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-surface-soft">
                      <span
                        className={`block h-full rounded-full ${
                          (g.hitRate ?? 0) >= 55
                            ? "bg-emerald-500/70"
                            : (g.hitRate ?? 0) >= 45
                            ? "bg-gold/70"
                            : "bg-red-500/60"
                        }`}
                        style={{ width: `${Math.max(2, Math.min(100, g.hitRate ?? 0))}%` }}
                      />
                    </span>
                    <span className="w-24 shrink-0 text-right text-xs tabular-nums text-muted">
                      {pct(g.hitRate)}
                      <span className="text-faint">
                        {" "}
                        ({g.won}/{g.won + g.lost})
                      </span>
                    </span>
                  </div>
                ))}
              </div>
              <p className="mt-2 text-xs text-faint">
                A market the model calls 55% should land about 55% of the time.
                These are hit rates, not edges: the bookmaker&apos;s price is
                sharper than the model, so a correct pick is not automatically a
                profitable one.
              </p>
            </section>
          )}

          <section className="space-y-2">
            {card.matches.map((m) => (
              <MatchCard
                key={key(m)}
                m={m}
                open={!!open[key(m)]}
                onToggle={() => setOpen((o) => ({ ...o, [key(m)]: !o[key(m)] }))}
              />
            ))}
          </section>
        </>
      )}
    </div>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wide text-muted">{label}</div>
      <div className="text-xl font-bold text-gold">{value}</div>
      {sub ? <div className="text-[11px] text-faint">{sub}</div> : null}
    </div>
  );
}