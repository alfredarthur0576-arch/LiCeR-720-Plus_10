"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { TipsResponse, Tip, SlipRecord } from "@/lib/types";
import AiBatchPanel from "@/components/AiBatchPanel";
import Crest from "@/components/Crest";
import LeagueLogo from "@/components/LeagueLogo";

/**
 * DAILY TIPS - one bet slip per target total price, built from upcoming matches.
 *
 * Each slip aims at a total price AND a range of leg counts: 10 odds over 9-12
 * matches, 20 over 12-17, 2000 over 34 or more. Both matter. A slip is judged on
 * what it pays, so the price is the target; the leg range is what was asked for,
 * and "10 odds from 12 matches" is a different product from "10 odds from 3"
 * even though the total is the same.
 *
 * WHAT THE RANGE IS NOT
 * A 10-odds slip of nine legs is nine 1.29 picks, and a 10-odds slip of three
 * legs is three 2.15 picks - the same 1-in-10 chance either way, because a leg's
 * fair odds IS 1 divided by its probability. Building one out of more matches
 * does not make it more likely to land. The difference only appears with real
 * bookmaker prices loaded, where every short-priced leg carries margin: 45 short
 * legs multiply the book's edge 45 times. The arithmetic is on each card so the
 * number is not mistaken for a promise.
 *
 * The legs come from the prediction model, spread across competitions, with
 * never two selections from the same match - a Code Hub slip in shape, though
 * these are the app's own picks rather than a bookmaker's.
 *
 * The odds shown are the model's own fair odds - 1 divided by its probability -
 * because the fetched fixtures carry no bookmaker price. A fair price is what a
 * selection is worth if the model is right. It is not what SportyBet would pay,
 * and when a real price is loaded the slip shows that instead and a real edge
 * appears beside each leg.
 *
 * Slips rebuild themselves once their matches have been played and are no
 * longer in the fixture list, which is why this refetches on an interval and
 * whenever the tab is brought back into view.
 */
// Left empty on purpose: the engine decides the targets and their leg-count
// ranges, so changing the shape of a slip needs no edit here.
const TARGETS = "";
const REFRESH_MS = 5 * 60 * 1000;

function money(o: number, dp = 2): string {
  return o.toLocaleString(undefined, {
    minimumFractionDigits: dp,
    maximumFractionDigits: dp,
  });
}

/** A probability, or "1 in N" once a percentage stops meaning anything. */
function probText(p: number): string {
  if (p >= 0.01) return `${(p * 100).toFixed(1)}%`;
  const inv = 1 / p;
  if (inv < 1e6) return `1 in ${Math.round(inv).toLocaleString()}`;
  return `1 in ${inv.toExponential(1).replace("e+", " x 10^")}`;
}

/**
 * Legs shown before the card is cut short. A 2000-odds slip is 45 matches, and
 * 45 rows in a third of the screen pushes the other two slips off the page
 * entirely - the number at the top of the card is the part that gets read.
 */
const LEGS_BEFORE_CUT = 10;

function TipCard({ tip }: { tip: Tip }) {
  const [allLegs, setAllLegs] = useState(false);
  const shown = allLegs ? tip.legs : tip.legs.slice(0, LEGS_BEFORE_CUT);
  const hidden = tip.legs.length - shown.length;

  return (
    <div className="rounded-xl border border-line bg-panel p-4">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-xs uppercase tracking-wide text-muted">
            {tip.target >= 1000
              ? `${tip.target.toLocaleString()} odds`
              : `${tip.target} odds`}{" "}
            slip
          </div>
          <div className="text-2xl font-bold text-gold">
            {money(tip.combined_odds)}
          </div>
          <div className="text-xs text-muted">
            stake 1 &rarr; pays {money(tip.combined_odds)}
          </div>
        </div>
        <div className="text-right text-xs text-muted">
          <div>
            {tip.n} {tip.n === 1 ? "match" : "matches"}
            {tip.leg_range ? (
              <span className="text-muted">
                {" "}
                ({tip.leg_range[0]}
                {tip.leg_range[1] ? `-${tip.leg_range[1]}` : "+"})
              </span>
            ) : null}
            {tip.relaxed && (
              <span
                className="text-gold-ink"
                title="There were not enough matches in this competition to fill the usual range, so the slip is shorter. It still pays the price it is labelled with."
              >
                {" "}
                &middot; shortened
              </span>
            )}
          </div>
          <div>
            {tip.leagues.length}{" "}
            {tip.leagues.length === 1 ? "league" : "leagues"}
            {tip.per_leg_low ? (
              <span className="text-muted">
                {" "}
                &middot; {tip.per_leg_low.toFixed(2)}-
                {tip.per_leg_high?.toFixed(2)} each
              </span>
            ) : null}
          </div>
          <div className="mt-0.5">model chance {probText(tip.model_prob)}</div>
        </div>
      </div>

      <ol className="space-y-1.5">
        {shown.map((l, i) => (
          <li
            key={`${l.div}-${l.home}-${l.away}-${l.code}`}
            className="flex items-center gap-2 rounded-lg bg-surface-soft px-2.5 py-1.5"
          >
            <span className="w-4 text-xs text-muted">{i + 1}.</span>
            <Crest team={l.home} size={18} />
            <span className="min-w-0 flex-1 truncate text-sm text-lead">
              {l.home} <span className="text-muted">v</span> {l.away}
            </span>
            <LeagueLogo div={l.div} height={10} maxWidth={40} />
            <span className="flex shrink-0 items-center gap-2">
              <span className="text-xs text-muted">{l.label}</span>
              <span className="w-11 text-right text-sm font-semibold text-gold">
                {money(l.odds)}
              </span>
            </span>
          </li>
        ))}
      </ol>

      {tip.legs.length > LEGS_BEFORE_CUT && (
        <button
          onClick={() => setAllLegs((a) => !a)}
          className="mt-2 w-full rounded-md border border-line px-2 py-1.5 text-xs text-muted hover:border-gold/60 hover:text-lead"
        >
          {allLegs
            ? "Show fewer"
            : `Show all ${tip.legs.length} matches (${hidden} more)`}
        </button>
      )}
    </div>
  );
}

/**
 * WHAT HAPPENED TO THE SLIPS ALREADY HANDED OUT
 *
 * The panel above rebuilds every few minutes and usually picks different matches
 * each time, so this is the only record of what was actually offered. The engine
 * writes each distinct set of picks to disk once and grades it when the results
 * turn up.
 *
 * THREE HONEST RULES
 * - An accumulator pays only if EVERY leg wins. There is no partial credit, and
 *   the leg count is on each row because 45 legs is a far worse bet than 11.
 * - "Waiting" is the normal state. The slip was built from matches that have not
 *   been played, and the results have to be downloaded before anything can be
 *   scored. It will not guess, and it will not report a result for a match it has
 *   no score for.
 * - A win is a rarity, not a reward for waiting. These are the model's own
 *   figures: 10 odds is about a 1-in-10 shot and 2000 odds about 1 in 2,000. The
 *   losses column is going to be the long one, and that is the arithmetic rather
 *   than a fault.
 */
function SlipHistory({ history, summary }: {
  history: SlipRecord[];
  summary: TipsResponse["historySummary"];
}) {
  const [open, setOpen] = useState(false);
  if (!history || !history.length) return null;

  const winners = history.filter((h) => h.status === "won");
  const waiting = history.filter((h) => h.status === "pending");

  return (
    <section className="mt-5 border-t border-line pt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-lead">
          Slips already handed out
        </h3>
        <div className="flex items-center gap-3 text-xs">
          <span className="text-emerald-400">{summary.won} won</span>
          <span className="text-red-400">{summary.lost} lost</span>
          <span className="text-muted">{summary.pending} waiting</span>
        </div>
      </div>

      {winners.length > 0 && (
        <div className="mt-3 space-y-2">
          {winners.map((h) => (
            <div
              key={h.sig}
              className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3"
            >
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="text-lg font-bold text-emerald-400">
                  Congratulations
                </span>
                <span className="text-sm text-lead">
                  your {h.target.toLocaleString()} odds slip paid
                </span>
              </div>
              <p className="mt-1 text-xs text-muted">
                Every one of its {h.legs} legs won, so{" "}
                {money(h.combined)} combined paid {money(h.combined)}. Built{" "}
                {h.built}, settled {h.settledOn}.
              </p>
            </div>
          ))}
        </div>
      )}

      <button
        onClick={() => setOpen((o) => !o)}
        className="mt-3 w-full rounded-lg border border-line px-2 py-1.5 text-xs text-muted hover:border-gold/60 hover:text-lead"
        aria-expanded={open}
      >
        {open ? "▾ Hide" : "▸ Show"}{" "}
        {history.length} slip{history.length === 1 ? "" : "s"} (
        {waiting.length} waiting)
      </button>

      {open && (
        <>
          <ul className="mt-2 space-y-1.5">
            {history.map((h) => (
              <li
                key={h.sig}
                className="rounded-lg bg-surface-soft px-2.5 py-2 text-xs"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${
                      h.status === "won"
                        ? "bg-emerald-500/25 text-emerald-400"
                        : h.status === "lost"
                        ? "bg-red-500/25 text-red-400"
                        : "bg-gold/20 text-gold-ink"
                    }`}
                    title={h.status}
                  >
                    {h.status === "won" ? "✓" : h.status === "lost" ? "✗" : "…"}
                  </span>
                  <span className="font-semibold text-lead">
                    {h.target.toLocaleString()} odds
                  </span>
                  <span className="text-muted">
                    {h.legs} legs · {money(h.combined)} · built {h.built}
                  </span>
                  <span className="ml-auto text-muted">
                    {h.status === "pending" ? (
                      <>
                        {/* The running count matters: once one leg is lost the
                            slip is already beaten, so saying only "waiting"
                            hides news the person wants. */}
                        {h.won > 0 && (
                          <span className="text-emerald-400">{h.won} won </span>
                        )}
                        {h.lost > 0 && (
                          <span className="text-red-400">{h.lost} lost </span>
                        )}
                        waiting on {h.unsettled}
                        {h.unsettled === 1 ? " result" : " results"}
                      </>
                    ) : (
                      <>
                        {h.won}/{h.won + h.lost} legs ·{" "}
                        <span
                          className={
                            h.status === "won" ? "text-emerald-400" : "text-red-400"
                          }
                        >
                          {h.status === "won" ? "won" : "lost"}
                        </span>
                      </>
                    )}
                  </span>
                </div>
                {h.lost > 0 && h.status === "pending" && (
                  <p className="mt-1 text-[11px] text-red-400">
                    Already beaten - {h.lost} of {h.legs} legs went the other way,
                    and one wrong leg loses the whole slip.
                  </p>
                )}
                {h.status === "lost" && h.lost > 0 && (
                  <p className="mt-1 text-[11px] text-muted">
                    One wrong leg loses the whole slip.{" "}
                    {h.lost} of {h.legs} legs went the other way.
                  </p>
                )}
                {h.status === "pending" && h.lost === 0 && h.won > 0 && (
                  <p className="mt-1 text-[11px] text-muted">
                    Still alive - every leg that has come in so far was right.
                  </p>
                )}
                {/* The legs themselves, each marked. The counts above say
                    "2 won, 1 lost"; this says WHICH, and why - a leg shown
                    red with its score answers "did that one lose?" without
                    sending the reader off to the results page. */}
                {(h.won > 0 || h.lost > 0) && (
                  <ul className="mt-1.5 space-y-0.5">
                    {(h.picks || [])
                      .filter((p) => p.status === "won" || p.status === "lost")
                      .map((p) => (
                        <li
                          key={`${p.div}-${p.home}-${p.away}-${p.code}`}
                          className="flex items-center gap-1.5 text-[11px]"
                        >
                          <span
                            className={`inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-full text-[9px] font-bold ${
                              p.status === "won"
                                ? "bg-emerald-500/25 text-emerald-400"
                                : "bg-red-500/25 text-red-400"
                            }`}
                          >
                            {p.status === "won" ? "✓" : "✗"}
                          </span>
                          <span
                            className={
                              p.status === "won" ? "text-muted" : "text-red-400/90"
                            }
                          >
                            {p.home} v {p.away}
                          </span>
                          <span className="truncate text-faint">{p.label}</span>
                          {p.score && (
                            <span className="ml-auto shrink-0 tabular-nums text-faint">
                              {p.score}
                            </span>
                          )}
                        </li>
                      ))}
                  </ul>
                )}
                {(h.won > 0 || h.lost > 0) && (h.unsettled || 0) > 0 && (
                  <p className="mt-1 text-[11px] text-faint">
                    {h.unsettled} leg{h.unsettled === 1 ? "" : "s"} still not
                    played, so this slip is not settled either way.
                  </p>
                )}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-[11px] text-faint">{summary.note}</p>
        </>
      )}
    </section>
  );
}

export default function DailyTips() {
  return (
    <div className="space-y-4">
      <DailyTipsInner />
      {/* Sits below the slips on purpose: it analyses them, so it is worth
          showing once the slips themselves are on screen to be analysed. */}
      <AiBatchPanel />
    </div>
  );
}

function DailyTipsInner() {
  const [data, setData] = useState<TipsResponse | null>(null);
  // How far ahead the slips may look. 0 is "everything on the calendar". A
  // shorter horizon is a different product: it settles sooner, so the results
  // can still be checked against the slip while it still matters.
  const [days, setDays] = useState(0);
  // Which competition the slips are drawn from. "" is the whole calendar, which
  // is the default because a slip is normally built from whatever is available.
  // But on a Champions League week the request is usually for THAT round - and
  // it is a materially different set of matches, not a filtered view of the
  // same thing, so it has to be a real choice rather than an implied one.
  const [div, setDiv] = useState("");
  const [leagues, setLeagues] = useState<
    Array<{ div: string; name: string; upcoming: number }>
  >([]);
  const [err, setErr] = useState("");
  const [open, setOpen] = useState(true);
  const [refreshedAt, setRefreshedAt] = useState<Date | null>(null);

  // The league list is small and rarely changes, so it is fetched once rather
  // than on every five-second slip refresh.
  useEffect(() => {
    api
      .leagues()
      .then(setLeagues)
      .catch(() => setLeagues([]));
  }, []);

  const load = useCallback(() => {
    api
      .tips(TARGETS, days, div)
      .then((d) => {
        setData(d);
        setErr("");
        setRefreshedAt(new Date());
      })
      .catch((e) =>
        setErr(e instanceof ApiError ? e.message : "Could not build today's tips.")
      );
  }, [days, div]);

  useEffect(() => {
    load();
    // Rebuild when the matches in the current slips have been played, and
    // whenever the tab comes back to the front after being left open.
    const t = setInterval(load, REFRESH_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") load();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(t);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [load]);

  const body = () => {
    if (err) return <p className="text-sm text-muted">{err}</p>;
    if (!data) return <p className="text-sm text-muted">Building tips...</p>;

    if (!data.slips.length) {
      return (
        <>
          <p className="text-sm text-muted">
            No upcoming fixtures are loaded, so there is nothing to build a tip
            from. Get them with
          </p>
          <p className="mt-2 rounded-lg bg-surface-soft px-3 py-2 text-sm text-gold">
            python tools\fetch_fixtures.py
          </p>
          <p className="mt-2 text-sm text-muted">
            then press Reload data on the Settings page.
          </p>
        </>
      );
    }

    return (
      <>
        {!data.priced && (
          <p className="mb-3 rounded-lg border border-gold/40 bg-gold-soft px-3 py-2 text-xs text-gold-ink">
            {data.note}
          </p>
        )}

        {/* How far ahead the slips may look. A shorter horizon is a genuinely
            different product rather than a filter: those matches settle sooner,
            so the results can still be checked against the slip while it
            matters, and the legs are less likely to have moved on. */}
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <span className="eyebrow">Look ahead</span>
          {[0, 3, 5, 7].map((d) => (
            <button
              key={d}
              onClick={() => setDays(d)}
              aria-pressed={days === d}
              className={`rounded-md border px-2 py-1 text-xs ${
                days === d
                  ? "border-gold bg-gold-soft text-gold-ink"
                  : "border-line text-muted hover:border-gold/60"
              }`}
              title={
                d === 0
                  ? "Every match currently on the calendar"
                  : `Only matches in the next ${d} day${d === 1 ? "" : "s"}`
              }
            >
              {d === 0 ? "All fixtures" : `${d} days`}
            </button>
          ))}
          {data.fixtures > 0 && (
            <span className="text-micro text-faint">
              {data.fixtures} matches on the calendar
            </span>
          )}
        </div>

        {/* Which competition the slips come from. This is not a view filter: a
            Champions League slip is built from sixteen matches, and one built
            from the whole calendar is a different set of picks with different
            risk, so it has to be asked for rather than assumed. */}
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <span className="eyebrow">Competition</span>
          <button
            onClick={() => setDiv("")}
            aria-pressed={div === ""}
            className={`rounded-md border px-2 py-1 text-xs ${
              div === ""
                ? "border-gold bg-gold-soft text-gold-ink"
                : "border-line text-muted hover:border-gold/60"
            }`}
            title="Build from every match on the calendar"
          >
            All competitions
          </button>
          {leagues
            .filter((l) => l.upcoming > 0)
            .map((l) => (
              <button
                key={l.div}
                onClick={() => setDiv(l.div)}
                aria-pressed={div === l.div}
                className={`rounded-md border px-2 py-1 text-xs ${
                  div === l.div
                    ? "border-gold bg-gold-soft text-gold-ink"
                    : "border-line text-muted hover:border-gold/60"
                }`}
                title={`Build from ${l.name} only — ${l.upcoming} upcoming ${
                  l.upcoming === 1 ? "match" : "matches"
                }`}
              >
                {l.name}
                <span className="ml-1 text-faint">{l.upcoming}</span>
              </button>
            ))}
          {div !== "" && (
            <span className="text-micro text-faint">
              slips built from{" "}
              {leagues.find((l) => l.div === div)?.name ?? div} only
            </span>
          )}
        </div>

        {/* Wide screens: three across. Below that they stack, because a 45-leg
            slip in a third of a phone screen is unreadable. */}
        <div className="grid gap-3 xl:grid-cols-3">
          {data.slips.map((t) => (
            <TipCard key={t.target} tip={t} />
          ))}
        </div>

        {data.missing.length > 0 && (
          <div className="mt-3 text-xs text-muted">
            {data.missing.map((m) => {
              const short =
                typeof m === "object" &&
                m.matchesAvailable < m.minLegs;
              return (
                <p key={String(m)} className="mb-1">
                  <span className="font-semibold text-lead">
                    {(typeof m === "object" ? m.target : m).toLocaleString()}{" "}
                    odds
                  </span>{" "}
                  {short ? (
                    <>
                      needs at least {m.minLegs} separate matches and there are
                      only {m.matchesAvailable} left - one match can only supply
                      one leg, so there is nothing to build it from. Run{" "}
                      <code className="text-gold">python tools\fetch_fixtures.py</code>{" "}
                      closer to matchday for more.
                    </>
                  ) : (
                    <>
                      could not be reached from the {data.fixtures} fixtures
                      available - the matches on offer do not combine to that
                      price.
                    </>
                  )}
                </p>
              );
            })}
          </div>
        )}

        <SlipHistory
          history={data.history}
          summary={data.historySummary}
        />

        <p className="mt-3 text-xs text-muted">
          The number beside each slip is the model&apos;s own estimate of how often
          it lands - 1 in 10, 1 in 20, 1 in 2,000 - and it is the same for a 10
          whether that is nine matches or twelve. Every extra match on a slip is
          another chance to be wrong, not another chance to be right, so the
          longer slips pay more and land far less often. Across this
          app&apos;s backtests the model picks the most likely result roughly
          46-52% of the time and the bookmakers&apos; prices are usually sharper,
          so treat these as a second opinion, not an edge.
        </p>
      </>
    );
  };

  return (
    <section className="card p-4">
      <div className="mb-3 flex items-center justify-between gap-3">
        <button
          className="text-left text-lead font-semibold"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
        >
          Daily Tips {open ? "▾" : "▸"}
        </button>
        <div className="flex items-center gap-3 text-xs text-muted">
          {data && (
            <span>
              {data.slips.length} slip{data.slips.length === 1 ? "" : "s"} from{" "}
              {data.fixtures} fixture{data.fixtures === 1 ? "" : "s"}
            </span>
          )}
          <button
            onClick={load}
            className="rounded-md border border-line px-2 py-1 hover:border-gold/60"
            title="Rebuild now"
          >
            New tips
          </button>
        </div>
      </div>

      {open && body()}

      {refreshedAt && open && (
        <p className="mt-3 text-[11px] text-muted">
          Updated {refreshedAt.toLocaleTimeString()} &middot; slips rebuild
          automatically once their matches have been played.
        </p>
      )}
    </section>
  );
}
