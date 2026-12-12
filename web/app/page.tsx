"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import Crest from "@/components/Crest";
import LeagueLogo from "@/components/LeagueLogo";
import { api, ApiError } from "@/lib/api";
import { formTone, num, shortDate } from "@/lib/format";
import type {
  Fixture,
  League,
  LiveMatch,
  ResultRow,
  TableData,
} from "@/lib/types";

function Stat({ value, caption }: { value: React.ReactNode; caption: string }) {
  return (
    <div className="rounded-xl2 bg-panel-2 px-4 py-3 text-center">
      <div className="text-title font-bold text-gold-ink">{value}</div>
      <div className="text-micro text-muted">{caption}</div>
    </div>
  );
}

function SectionCard({
  title,
  children,
  action,
}: {
  title?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <section className="card p-4">
      {(title || action) && (
        <header className="mb-3 flex items-center justify-between gap-3">
          {title ? <h2 className="text-lead font-semibold">{title}</h2> : <span />}
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export default function Dashboard() {
  const [leagues, setLeagues] = useState<League[]>([]);
  const [div, setDiv] = useState("");
  const [table, setTable] = useState<TableData | null>(null);
  const [fixtures, setFixtures] = useState<Fixture[]>([]);
  const [results, setResults] = useState<ResultRow[]>([]);
  const [tab, setTab] = useState<"teams" | "fixtures" | "results">("fixtures");
  const [teams, setTeams] = useState<string[]>([]);
  const [live, setLive] = useState<LiveMatch[]>([]);
  // Whether live scores can work at all. Used to explain an empty panel rather
  // than leaving the user to work out whether "no matches" means "no key".
  const [liveKey, setLiveKey] = useState<"unknown" | "ok" | "missing">(
    "unknown"
  );
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .leagues()
      .then((ls) => {
        setLeagues(ls);
        const first = ls.find((l) => !l.cup && l.matches > 0) || ls[0];
        if (first) setDiv(first.div);
      })
      .catch((e) =>
        setErr(e instanceof ApiError ? e.message : "Could not load leagues.")
      )
      .finally(() => setLoading(false));
  }, []);

  const load = useCallback(async (d: string) => {
    if (!d) return;
    try {
      const [t, f, r, tm] = await Promise.all([
        api.table(d),
        api.fixtures(d),
        api.results(d, 12),
        api.teams(d),
      ]);
      setTable(t);
      setFixtures(f);
      setResults(r);
      setTeams(tm.teams);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Could not load this league.");
    }
  }, []);

  useEffect(() => {
    void load(div);
  }, [div, load]);

  useEffect(() => {
    let stop = false;
    let id: ReturnType<typeof setInterval> | undefined;

    // /api/live/stats rather than /api/live: same single request for the clock
    // and score, but the statistics come with it, so the Dashboard can show
    // shots and cards without the user having to open another page.
    const tick = () =>
      api
        .liveStats(false)
        .then((l) => {
          if (!stop) setLive(l.matches);
        })
        .catch(() => undefined);

    // The interval is armed once Settings has answered, so it genuinely
    // honours the configured poll rate. Arming it first with a default and
    // reading the setting afterwards would quietly ignore the setting, which is
    // the sort of thing that looks correct and is not.
    void api
      .settings()
      .then((s) => {
        if (stop) return;
        setLiveKey(s.live.configured ? "ok" : "missing");
        tick();
        id = setInterval(
          tick,
          Math.max(1, s.live.pollMinutes || 3) * 60 * 1000
        );
      })
      .catch(() => {
        // Settings unreachable. Still poll, on the default, rather than
        // showing a permanently empty panel.
        if (stop) return;
        setLiveKey("unknown");
        tick();
        id = setInterval(tick, 3 * 60 * 1000);
      });

    return () => {
      stop = true;
      if (id) clearInterval(id);
    };
  }, []);

  const next = fixtures[0];
  // Live matches bucketed by league. Built from the loaded list rather than from
  // the feed, so a league with nothing on still appears - that is the whole point
  // of showing all of them.
  const liveByDiv = useMemo(
    () => {
      const by: Record<string, LiveMatch[]> = {};
      for (const m of live) (by[m.div] ||= []).push(m);
      return by;
    },
    [live]
  );
  const liveDivsInPlay = leagues.filter((l) => (liveByDiv[l.div] || []).length);
  const totals = leagues.reduce(
    (a, l) => ({ matches: a.matches + l.matches }),
    { matches: 0 }
  );
  const teamCount = teams.length;
  const lastAny = leagues.map((l) => l.last).filter(Boolean).sort().pop();

  if (err) {
    return (
      <div className="card p-5">
        <h1 className="text-title font-bold">LiCeR-720+</h1>
        <p className="mt-2 text-sm text-muted">{err}</p>
        <p className="mt-3 text-micro text-faint">
          Start the engine with <code className="font-mono">python server/app.py</code>, then reload.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <header className="flex items-end justify-between gap-4">
        <div>
          <h1 className="text-display font-bold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted">
            {leagues.length} leagues &nbsp;·&nbsp; {totals.matches.toLocaleString()} matches
            loaded &nbsp;·&nbsp; data up to {shortDate(lastAny || "")}
          </p>
        </div>
        <div className="flex items-center gap-3">
          {/* The logo sits beside the dropdown, not inside it: a <select> cannot
              hold an image, and competition logos are mixed shapes anyway. */}
          <div className="hidden h-8 w-24 shrink-0 items-center justify-end sm:flex">
            {div && <LeagueLogo div={div} height={26} />}
          </div>
          <select
            className="input w-auto"
            value={div}
            onChange={(e) => setDiv(e.target.value)}
            aria-label="League"
          >
            {leagues.map((l) => (
              <option key={l.div} value={l.div}>
                {l.name}
              </option>
            ))}
          </select>
        </div>
      </header>

      {/*
        ALWAYS rendered. This used to be `live.length > 0 && ...`, which meant
        that with no API key the panel did not merely show nothing - it did not
        exist, and the Dashboard looked exactly as it would on a day with no
        football on. An absent widget cannot be distinguished from a working
        one that happens to be idle, which is precisely the confusion this
        whole feature has already caused once.
      */}
      <div
        className={`card p-3 ${
          live.length > 0 ? "border-red/50" : "border-border"
        }`}
      >
        <div className="mb-2 flex items-center justify-between gap-2">
          <p className="eyebrow flex items-center gap-2">
            {live.length > 0 && (
              <span className="h-2 w-2 animate-pulse rounded-full bg-red" />
            )}
            Live now
          </p>
          {live.length > 0 && (
            <Link
              href="/live-scores"
              className="text-micro text-muted underline hover:text-lead"
            >
              Full scores &amp; statistics
            </Link>
          )}
        </div>

        {liveKey === "missing" ? (
          <p className="text-sm text-muted">
            <span className="font-semibold text-gold-ink">
              Live scores are switched off.
            </span>{" "}
            No API key is set, so nothing is being asked and this panel will
            stay empty even when matches are playing. Add a free key in{" "}
            <Link href="/settings" className="underline hover:text-lead">
              Settings &rarr; Live
            </Link>
            .
          </p>
        ) : liveKey === "unknown" ? (
          <p className="text-sm text-faint">Checking live scores...</p>
        ) : live.length === 0 ? (
          <p className="text-sm text-muted">
            Nothing in play right now. This refreshes every few minutes.
          </p>
        ) : (
          <div className="space-y-3">
            {/* Grouped by competition, and every league shown even when it has
                nothing on. A flat list of only the live matches makes a busy
                Saturday and a dead Tuesday look alike; the empty leagues are
                the context that tells them apart. */}
            <p className="text-micro text-faint">
              {live.length} match{live.length === 1 ? "" : "es"} in play across{" "}
              {liveDivsInPlay.length} of your {leagues.length} leagues.
            </p>
            {leagues.map((l) => {
              const rows = liveByDiv[l.div] || [];
              return (
                <div key={l.div}>
                  <div className="mb-1 flex items-center gap-2">
                    <LeagueLogo div={l.div} height={14} maxWidth={52} />
                    <span className="text-micro font-semibold text-muted">
                      {l.name}
                    </span>
                    {rows.length > 0 ? (
                      <span className="rounded bg-red/20 px-1.5 text-micro font-bold text-red-400">
                        {rows.length}
                      </span>
                    ) : (
                      <span className="text-micro text-faint">nothing on</span>
                    )}
                  </div>
                  {rows.length > 0 && (
                    <ul className="space-y-2">
                      {rows.map((m) => (
                        <li key={m.id} className="text-sm">
                          <div className="flex items-center gap-2">
                            <span className="min-w-0 flex-1 truncate font-semibold">
                              {m.home}
                            </span>
                            <span className="shrink-0 font-mono font-bold">
                              {m.home_goals ?? 0}-{m.away_goals ?? 0}
                            </span>
                            <span className="min-w-0 flex-1 truncate text-right">
                              {m.away}
                            </span>
                            <span className="w-9 shrink-0 text-right text-micro text-faint">
                              {m.status === "HT"
                                ? "HT"
                                : m.minute
                                ? `${m.minute}'`
                                : m.status === "FT"
                                ? "FT"
                                : ""}
                            </span>
                          </div>
                          {/* The compact figures. Only present once the provider
                              has reported them, so an absent row means "not
                              reported" and not "zero". */}
                          {m.stats && m.stats.length > 0 && (
                            <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-micro text-faint">
                              {m.stats.slice(0, 6).map((s) => (
                                <span key={s.key}>
                                  {s.home ?? "-"} / {s.away ?? "-"} {s.label}
                                </span>
                              ))}
                            </div>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Competition strip: one clickable tile per loaded competition, using the
          real league logos where the engine has them. */}
      {leagues.length > 1 && (
        <div className="no-print flex gap-2 overflow-x-auto pb-1">
          {leagues.map((l) => {
            const active = l.div === div;
            return (
              <button
                key={l.div}
                onClick={() => setDiv(l.div)}
                title={l.name}
                aria-pressed={active}
                className={`flex h-14 w-24 shrink-0 flex-col items-center justify-center gap-1.5 rounded-xl border px-2 transition-colors ${
                  active
                    ? "border-gold bg-gold-soft"
                    : "border-border bg-panel hover:border-border-strong"
                }`}
              >
                <LeagueLogo div={l.div} height={20} />
                <span className="w-full truncate text-center text-micro text-muted">
                  {l.name}
                </span>
              </button>
            );
          })}
        </div>
      )}

      {next && (
        <Link
          href={`/predictions?div=${encodeURIComponent(div)}&home=${encodeURIComponent(
            next.home
          )}&away=${encodeURIComponent(next.away)}&date=${encodeURIComponent(next.date)}`}
          className="card block p-4 transition-colors hover:border-gold"
        >
          <p className="eyebrow mb-3">Next up &nbsp;·&nbsp; {shortDate(next.date)} {next.time}</p>
          <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3">
            <div className="flex flex-col items-center gap-1.5 rounded-xl bg-[var(--feature-home)] px-3 py-4">
              <Crest team={next.home} size={48} />
              <span className="text-center text-base font-bold text-[var(--feature-home-text)]">
                {next.home}
              </span>
            </div>
            <span className="text-xl font-extrabold text-gold-ink">VS</span>
            <div className="flex flex-col items-center gap-1.5 rounded-xl bg-[var(--feature-away)] px-3 py-4">
              <Crest team={next.away} size={48} />
              <span className="text-center text-base font-bold text-[var(--feature-away-text)]">
                {next.away}
              </span>
            </div>
          </div>
          <p className="mt-3 text-center text-micro text-faint">Tap to analyse</p>
        </Link>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <Stat value={leagues.length} caption="Leagues loaded" />
        <Stat value={totals.matches.toLocaleString()} caption="Matches loaded" />
        <Stat value={teamCount} caption="Teams tracked" />
        <Stat value={fixtures.length} caption="Fixtures loaded" />
        <Stat value={lastAny ? shortDate(lastAny).slice(-7) : "-"} caption="Data through" />
      </div>

      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <SectionCard>
          <div className="mb-3 flex gap-1 border-b border-border">
            {(
              [
                ["fixtures", `Fixtures (${fixtures.length})`],
                ["results", "Results"],
                ["teams", `Teams (${teams.length})`],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                onClick={() => setTab(key)}
                className={`-mb-px border-b-2 px-3 py-2 text-sm font-semibold transition-colors ${
                  tab === key
                    ? "border-gold text-gold-ink"
                    : "border-transparent text-muted hover:text-text"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {tab === "fixtures" &&
            (fixtures.length ? (
              <ul className="divide-y divide-border">
                {fixtures.slice(0, 20).map((f, i) => (
                  <li key={i}>
                    <Link
                      href={`/predictions?div=${encodeURIComponent(f.div)}&home=${encodeURIComponent(
                        f.home
                      )}&away=${encodeURIComponent(f.away)}&date=${encodeURIComponent(f.date)}`}
                      className="flex items-center gap-3 py-2 text-sm transition-colors hover:bg-panel-2"
                    >
                      <span className="w-24 shrink-0 text-micro text-faint">
                        {shortDate(f.date).slice(0, 6)} {f.time}
                      </span>
                      <Crest team={f.home} size={20} />
                      <span className="min-w-0 flex-1 truncate text-right">{f.home}</span>
                      <span className="shrink-0 text-faint">v</span>
                      <span className="min-w-0 flex-1 truncate">{f.away}</span>
                      <Crest team={f.away} size={20} />
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="py-6 text-center text-sm text-muted">
                No upcoming fixtures loaded. Save football-data.co.uk&apos;s{" "}
                <code className="font-mono">fixtures.csv</code> into the data folder, or pick two
                teams on the Predictions page.
              </p>
            ))}

          {tab === "results" &&
            (results.length ? (
              <ul className="divide-y divide-border">
                {results.map((r, i) => (
                  <li key={i} className="flex items-center gap-3 py-2 text-sm">
                    <span className="w-24 shrink-0 text-micro text-faint">{shortDate(r.date)}</span>
                    <Crest team={r.home} size={20} />
                    <span className="min-w-0 flex-1 truncate text-right">{r.home}</span>
                    <span className="shrink-0 rounded-md bg-panel-2 px-2 py-0.5 font-mono text-sm font-bold">
                      {r.hg}-{r.ag}
                    </span>
                    <span className="min-w-0 flex-1 truncate">{r.away}</span>
                    <Crest team={r.away} size={20} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="py-6 text-center text-sm text-muted">No results loaded.</p>
            ))}

          {tab === "teams" && (
            <ul className="grid grid-cols-3 gap-3 sm:grid-cols-4 md:grid-cols-6">
              {teams.map((t) => (
                <li key={t}>
                  <Link
                    href={`/analysis?div=${encodeURIComponent(div)}&home=${encodeURIComponent(t)}`}
                    className="flex flex-col items-center gap-1.5 rounded-xl p-2 text-center transition-colors hover:bg-panel-2"
                  >
                    <Crest team={t} size={40} />
                    <span className="line-clamp-2 text-micro">{t}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </SectionCard>

        <div className="space-y-4">
          {/* The bet slips used to be rendered here. They have their own page
              (/daily-tips) now: three slips, the 2000-odds one 45 matches long,
              pushed the standings and the honesty note a screen off the bottom
              of the Dashboard. */}

          <SectionCard title="Standings">
            {table && table.rows.length ? (
              <div className="max-h-80 overflow-auto">
                <table className="w-full">
                  <thead className="sticky top-0 bg-panel">
                    <tr>
                      <th className="th w-6">#</th>
                      <th className="th">Team</th>
                      <th className="th text-right">P</th>
                      <th className="th text-right">GD</th>
                      <th className="th text-right">Pts</th>
                      <th className="th text-right">Form</th>
                    </tr>
                  </thead>
                  <tbody>
                    {table.rows.map((r, i) => (
                      <tr key={r.team} className="border-t border-border/60">
                        <td className="td text-center text-muted">{i + 1}</td>
                        <td className="td">
                          <Link
                            href={`/analysis?div=${encodeURIComponent(div)}&home=${encodeURIComponent(
                              r.team
                            )}`}
                            className="flex items-center gap-2 hover:text-gold-ink"
                          >
                            <Crest team={r.team} size={20} />
                            <span className="truncate font-semibold">{r.team}</span>
                          </Link>
                        </td>
                        <td className="td text-right font-mono">{r.p}</td>
                        <td className="td text-right font-mono">
                          {r.gd > 0 ? `+${r.gd}` : r.gd}
                        </td>
                        <td className="td text-right font-mono font-extrabold text-gold-ink">
                          {r.pts}
                        </td>
                        <td className="td text-right font-mono text-micro">
                          {r.form.slice(-3).split("").map((ch, k) => (
                            <span key={k} className={formTone(ch)}>
                              {ch}
                            </span>
                          ))}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="py-4 text-center text-sm text-muted">No standings for this league.</p>
            )}
          </SectionCard>

          <SectionCard title="Model honesty">
            <p className="text-sm text-muted">
              This tool replays the model on real past matches. It is a second opinion and a
              record book, not a money machine.
            </p>
            <Link href="/model-check" className="btn mt-3 w-full">
              See how it has done
            </Link>
          </SectionCard>
        </div>
      </div>

      {loading && <p className="text-center text-sm text-faint">Loading…</p>}
      <p className="pt-2 text-center text-micro text-faint">
        Expected goals and probabilities are statistical estimates built on past results. They are
        not guarantees. Never stake money you cannot afford to lose.
      </p>
    </div>
  );
}
