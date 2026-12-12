"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { OddsBoard, BoardMatch } from "@/lib/types";
import Crest from "@/components/Crest";
import LeagueLogo from "@/components/LeagueLogo";

/**
 * MARKET ANALYSIS - every upcoming match with the model's price on each market.
 *
 * This is the full list rather than a chosen slip, so a slip can be put together
 * by hand and compared against the suggested ones on the Daily Tips page. Each
 * match shows every market that league's data supports, with the model's
 * probability beside the price, so it is clear which number came from where.
 *
 * The prices are the model's fair odds - 1 divided by its probability - unless a
 * real bookmaker price is loaded, in which case that is used and the leg says so.
 */
function oddsText(o: number): string {
  return o.toFixed(2);
}

function MatchCard({ m, expand, onToggle }: {
  m: BoardMatch;
  expand: boolean;
  onToggle: () => void;
}) {
  return (
    <div className="rounded-xl border border-line bg-panel">
      <button
        className="flex w-full items-center gap-3 p-3 text-left"
        onClick={onToggle}
        aria-expanded={expand}
      >
        <Crest team={m.home} size={26} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold text-lead">
            {m.home} <span className="text-muted">v</span> {m.away}
          </div>
          <div className="flex items-center gap-2 text-xs text-muted">
            <LeagueLogo div={m.div} height={9} maxWidth={36} />
            <span>{m.date}</span>
            {m.time ? <span>{m.time}</span> : null}
          </div>
        </div>
        <div className="shrink-0 text-right text-xs">
          <div className="text-muted">top pick</div>
          <div className="font-semibold text-gold">
            {(m.confidence * 100).toFixed(0)}%
          </div>
        </div>
        <span className="text-muted">{expand ? "▾" : "▸"}</span>
      </button>

      {expand && (
        <div className="border-t border-line px-3 pb-3 pt-2">
          {Object.entries(m.markets).map(([group, picks]) => (
            <div key={group} className="mb-2 last:mb-0">
              <div className="mb-1 text-[11px] uppercase tracking-wide text-muted">
                {group}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {picks.map((p) => (
                  <span
                    /* The code alone is not unique: it is the market line, and
                       "Over 2.5" and "Under 2.5" are both OU2.5. */
                    key={`${p.code}-${p.selection}`}
                    title={
                      p.priced
                        ? `${p.verdict || "priced"} - model ${(p.prob * 100).toFixed(0)}%`
                        : `model ${(p.prob * 100).toFixed(0)}% - fair odds, no bookmaker price loaded`
                    }
                    className="inline-flex items-center gap-1.5 rounded-md bg-surface-soft px-2 py-1 text-xs"
                  >
                    <span className="text-muted">{p.label}</span>
                    <span className="font-semibold text-gold">
                      {oddsText(p.odds)}
                    </span>
                    <span className="text-muted">
                      {(p.prob * 100).toFixed(0)}%
                    </span>
                    {p.priced && p.edge != null && p.edge > 0 ? (
                      <span className="text-emerald-400">+</span>
                    ) : null}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function AllMatches() {
  const [board, setBoard] = useState<OddsBoard | null>(null);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [query, setQuery] = useState("");
  const [onlyPriced, setOnlyPriced] = useState(false);

  const load = useCallback(() => {
    api
      .oddsBoard()
      .then((d) => {
        setBoard(d);
        setErr("");
      })
      .catch((e) =>
        setErr(
          e instanceof ApiError ? e.message : "Could not load the matches."
        )
      );
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 5 * 60 * 1000);
    return () => clearInterval(t);
  }, [load]);

  const filtered = useMemo(() => {
    if (!board) return [];
    const q = query.trim().toLowerCase();
    return board.matches.filter((m) => {
      if (onlyPriced) {
        const anyPriced = Object.values(m.markets).some((rows) =>
          rows.some((r) => r.priced)
        );
        if (!anyPriced) return false;
      }
      if (!q) return true;
      return (
        m.home.toLowerCase().includes(q) ||
        m.away.toLowerCase().includes(q) ||
        m.league.toLowerCase().includes(q)
      );
    });
  }, [board, query, onlyPriced]);

  const key = (m: BoardMatch) => `${m.div}-${m.date}-${m.home}-${m.away}`;

  return (
    <div className="space-y-4">
      <section className="card p-4">
        <h1 className="text-lg font-semibold text-lead">Market Analysis</h1>
        <p className="mt-1 text-sm text-muted">
          Every upcoming match with the model&apos;s price on each market, so you
          can build a slip yourself and compare it with the suggested ones on
          the Daily Tips page. Open a match to see every market that league
          supports.
        </p>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter by team or league"
            className="min-w-[200px] flex-1 rounded-lg border border-line bg-surface-soft px-3 py-1.5 text-sm text-lead placeholder:text-muted"
          />
          <button
            onClick={load}
            className="rounded-md border border-line px-2 py-1.5 text-sm hover:border-gold/60"
          >
            Refresh
          </button>
          {board && board.priced ? null : (
            <span className="text-xs text-muted">
              fair odds (1 / model probability) - add prices on Predictions for
              real ones
            </span>
          )}
        </div>
      </section>

      {err && (
        <section className="card p-4">
          <p className="text-sm text-muted">{err}</p>
        </section>
      )}

      {!board && !err && (
        <section className="card p-4">
          <p className="text-sm text-muted">Loading matches...</p>
        </section>
      )}

      {board && (
        <>
          {board.count === 0 ? (
            <section className="card p-4">
              <h2 className="mb-2 text-lead font-semibold">No upcoming matches</h2>
              <p className="text-sm text-muted">
                Fetch them with
              </p>
              <p className="mt-2 rounded-lg bg-surface-soft px-3 py-2 text-sm text-gold">
                python tools\fetch_fixtures.py
              </p>
              <p className="mt-2 text-sm text-muted">
                then press Reload data on the Settings page.
              </p>
            </section>
          ) : (
            <>
              <p className="px-1 text-xs text-muted">
                {filtered.length} of {board.count} match
                {board.count === 1 ? "" : "es"}
                {query ? ` matching "${query}"` : ""}
              </p>
              <div className="space-y-2">
                {filtered.map((m) => (
                  <MatchCard
                    key={key(m)}
                    m={m}
                    expand={!!open[key(m)]}
                    onToggle={() =>
                      setOpen((o) => ({ ...o, [key(m)]: !o[key(m)] }))
                    }
                  />
                ))}
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}
