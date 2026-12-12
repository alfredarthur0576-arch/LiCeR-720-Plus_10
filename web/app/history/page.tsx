"use client";

import { useCallback, useEffect, useState } from "react";

import Crest from "@/components/Crest";
import { api, ApiError } from "@/lib/api";
import { money, pct, shortDate } from "@/lib/format";
import type { Bet, Stats } from "@/lib/types";

const FILTERS = ["All", "Pending", "Won", "Lost", "Void"];

function tone(status: string) {
  if (status === "Won") return "text-green-ink";
  if (status === "Lost") return "text-red-ink";
  if (status === "Pending") return "text-gold-ink";
  return "text-faint";
}

function Stat({ value, caption, tone: t }: { value: string; caption: string; tone?: string }) {
  return (
    <div className="rounded-xl2 bg-panel-2 px-3 py-2 text-center">
      <div className={`text-lead font-bold ${t || "text-gold-ink"}`}>{value}</div>
      <div className="text-micro text-muted">{caption}</div>
    </div>
  );
}

export default function HistoryPage() {
  const [filter, setFilter] = useState("All");
  const [bets, setBets] = useState<Bet[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [err, setErr] = useState("");
  const [note, setNote] = useState("");

  const load = useCallback(async (f: string) => {
    try {
      const r = await api.history(f === "All" ? "" : f);
      setBets(r.bets);
      setStats(r.stats);
      setErr("");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not load your history.");
    }
  }, []);

  useEffect(() => {
    void load(filter);
  }, [filter, load]);

  const settle = async (id: number, status: string) => {
    try {
      await api.settleBet(id, status);
      await load(filter);
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : "Could not update that bet.");
    }
  };

  const remove = async (id: number) => {
    try {
      await api.deleteBet(id);
      await load(filter);
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : "Could not delete that bet.");
    }
  };

  const autoSettle = async () => {
    setNote("Checking loaded results...");
    try {
      const r = await api.autoSettle();
      setNote(`${r.settled} pending bet(s) settled from your loaded results.`);
      await load(filter);
    } catch (e) {
      setNote(e instanceof ApiError ? e.message : "Could not settle.");
    }
  };

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-display font-bold tracking-tight">History</h1>
          <p className="text-sm text-muted">
            Every prediction you saved, and what it did. This is the record book, not a scoreboard.
          </p>
        </div>
        <div className="no-print flex items-center gap-2">
          <button className="btn" onClick={() => void autoSettle()}>
            Auto-settle from loaded results
          </button>
        </div>
      </header>

      {stats && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
          <Stat value={String(stats.total)} caption="Saved" />
          <Stat value={String(stats.won)} caption="Won" tone="text-green-ink" />
          <Stat value={String(stats.lost)} caption="Lost" tone="text-red-ink" />
          <Stat value={String(stats.pending)} caption="Pending" />
          <Stat value={`${stats.hit_rate.toFixed(1)}%`} caption="Hit rate" />
          <Stat value={stats.staked.toFixed(2)} caption="Staked" />
          <Stat
            value={money(stats.profit)}
            caption="Profit"
            tone={stats.profit > 0 ? "text-green-ink" : stats.profit < 0 ? "text-red-ink" : undefined}
          />
          <Stat
            value={`${stats.roi.toFixed(1)}%`}
            caption="ROI"
            tone={stats.roi > 0 ? "text-green-ink" : stats.roi < 0 ? "text-red-ink" : undefined}
          />
        </div>
      )}

      <div className="no-print flex gap-1 border-b border-border">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-semibold transition-colors ${
              filter === f ? "border-gold text-gold-ink" : "border-transparent text-muted hover:text-text"
            }`}
          >
            {f}
          </button>
        ))}
      </div>

      {err && (
        <p className="rounded-xl2 border border-red/40 bg-red-soft px-4 py-3 text-sm text-red-ink">{err}</p>
      )}
      {note && <p className="text-sm text-muted">{note}</p>}

      <section className="card overflow-hidden">
        {bets.length === 0 ? (
          <p className="p-10 text-center text-sm text-muted">
            Nothing here yet. Save a few selections from the Predictions page and they will appear
            here, then settle against your loaded results.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="th">Date</th>
                  <th className="th">Match</th>
                  <th className="th">Pick</th>
                  <th className="th text-right">Model</th>
                  <th className="th text-right">Odds</th>
                  <th className="th text-right">Stake</th>
                  <th className="th text-center">Status</th>
                  <th className="th">Result</th>
                  <th className="th text-right">Profit</th>
                  <th className="th no-print" />
                </tr>
              </thead>
              <tbody>
                {bets.map((b) => (
                  <tr key={b.id} className="border-t border-border/50">
                    <td className="td text-micro text-muted">{shortDate(b.match_date)}</td>
                    <td className="td">
                      <span className="inline-flex items-center gap-2">
                        <Crest team={b.home} size={18} />
                        {b.home} v {b.away}
                        <Crest team={b.away} size={18} />
                      </span>
                    </td>
                    <td className="td">{b.label || b.selection}</td>
                    <td className="td text-right font-mono">{pct(b.model_prob, 0)}</td>
                    <td className="td text-right font-mono">{b.odds ? b.odds.toFixed(2) : "-"}</td>
                    <td className="td text-right font-mono">{b.stake ? b.stake.toFixed(2) : "-"}</td>
                    <td className={`td text-center font-bold ${tone(b.status)}`}>{b.status}</td>
                    <td className="td text-muted">{b.result || "-"}</td>
                    <td
                      className={`td text-right font-mono font-bold ${
                        b.profit > 0 ? "text-green-ink" : b.profit < 0 ? "text-red-ink" : "text-faint"
                      }`}
                    >
                      {b.status === "Won" || b.status === "Lost" ? money(b.profit) : ""}
                    </td>
                    <td className="td no-print">
                      <div className="flex items-center justify-end gap-1">
                        {b.status === "Pending" && (
                          <>
                            <button
                              className="btn px-2 py-1 text-micro"
                              onClick={() => void settle(b.id, "Won")}
                            >
                              Won
                            </button>
                            <button
                              className="btn px-2 py-1 text-micro"
                              onClick={() => void settle(b.id, "Lost")}
                            >
                              Lost
                            </button>
                          </>
                        )}
                        <button
                          className="btn btn-ghost px-2 py-1 text-micro"
                          onClick={() => void remove(b.id)}
                          aria-label="Delete"
                        >
                          ✕
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {stats && Object.keys(stats.by_market).length > 0 && (
        <section className="card p-4">
          <h2 className="mb-3 text-lead font-semibold">By market</h2>
          <table className="w-full">
            <thead>
              <tr>
                <th className="th">Market</th>
                <th className="th text-right">Settled</th>
                <th className="th text-right">Won</th>
                <th className="th text-right">Profit</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(stats.by_market).map(([k, v]) => (
                <tr key={k} className="border-t border-border/50">
                  <td className="td">{k}</td>
                  <td className="td text-right font-mono">{v.n}</td>
                  <td className="td text-right font-mono">{v.won}</td>
                  <td
                    className={`td text-right font-mono font-bold ${
                      v.profit > 0 ? "text-green-ink" : v.profit < 0 ? "text-red-ink" : "text-faint"
                    }`}
                  >
                    {money(v.profit)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <p className="text-center text-micro text-faint">
        A hit rate is not profit. Short-priced favourites win often and still lose money over time.
      </p>
    </div>
  );
}
