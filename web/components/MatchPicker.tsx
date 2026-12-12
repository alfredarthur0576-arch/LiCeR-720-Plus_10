"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { api, ApiError } from "@/lib/api";
import LeagueLogo from "@/components/LeagueLogo";
import type { League } from "@/lib/types";

export type Selection = {
  div: string;
  home: string;
  away: string;
  date: string;
};

/**
 * League + two teams, shared by the Predictions and Analysis pages. Keeps the
 * last choice in the URL so a prediction can be linked to or reloaded, and falls
 * back to a sensible default (the top two clubs in the table) so the page is
 * never empty just because someone landed on it directly.
 */
export default function MatchPicker({
  value,
  onChange,
}: {
  value: Selection;
  onChange: (next: Selection) => void;
}) {
  const [leagues, setLeagues] = useState<League[]>([]);
  const [teams, setTeams] = useState<string[]>([]);
  const [fixtures, setFixtures] = useState<Array<{ date: string; home: string; away: string }>>([]);
  const [err, setErr] = useState("");

  // Load the league list once.
  useEffect(() => {
    let alive = true;
    api
      .leagues()
      .then((ls) => {
        if (!alive) return;
        setLeagues(ls);
        if (!value.div && ls.length) {
          const first = ls.find((l) => !l.cup && l.matches > 0) || ls[0];
          if (first) onChange({ ...value, div: first.div });
        }
      })
      .catch((e) =>
        setErr(e instanceof ApiError ? e.message : "Could not load leagues.")
      );
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Load teams + fixtures whenever the league changes.
  useEffect(() => {
    if (!value.div) return;
    let alive = true;
    api
      .teams(value.div)
      .then((t) => {
        if (!alive) return;
        setTeams(t.teams);
        setFixtures(t.fixtures || []);
        // Default to the next fixture if the current pick is not valid here.
        if (t.teams.length >= 2) {
          const keepHome = t.teams.includes(value.home);
          const keepAway = t.teams.includes(value.away) && t.teams.includes(value.home);
          if (!keepHome || !keepAway) {
            const f = (t.fixtures || [])[0];
            onChange({
              div: value.div,
              home: f ? f.home : t.teams[0],
              away: f ? f.away : t.teams[1],
              date: f ? f.date : "",
            });
          }
        }
      })
      .catch((e) =>
        setErr(e instanceof ApiError ? e.message : "Could not load this league.")
      );
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value.div]);

  const set = useCallback(
    (patch: Partial<Selection>) => onChange({ ...value, ...patch }),
    [value, onChange]
  );

  const fixtureOptions = useMemo(
    () =>
      fixtures.slice(0, 40).map((f) => ({
        key: `${f.date}|${f.home}|${f.away}`,
        label: `${f.date}   ${f.home}  v  ${f.away}`,
      })),
    [fixtures]
  );

  if (err) {
    return (
      <div className="rounded-xl2 border border-red/40 bg-red-soft px-4 py-3 text-sm text-red-ink">
        {err}
      </div>
    );
  }

  return (
    <div className="card flex flex-wrap items-end gap-3 p-3">
      <div className="min-w-[11rem] flex-1">
        <span className="eyebrow mb-1 block">League</span>
        {/* Logo beside the dropdown: a <select> cannot hold an image. */}
        <div className="flex items-center gap-2">
          <div className="flex h-9 w-16 shrink-0 items-center justify-end">
            {value.div && <LeagueLogo div={value.div} height={22} />}
          </div>
          <select
            className="input"
            value={value.div}
            onChange={(e) => set({ div: e.target.value, date: "" })}
            aria-label="League"
          >
            {leagues.map((l) => (
              <option key={l.div} value={l.div}>
                {l.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <label className="min-w-[9rem] flex-1">
        <span className="eyebrow mb-1 block">Home</span>
        <select
          className="input"
          value={value.home}
          onChange={(e) => set({ home: e.target.value })}
        >
          {!value.home && <option value="">Pick a team</option>}
          {teams.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </label>

      <span className="pb-2.5 text-muted">v</span>

      <label className="min-w-[9rem] flex-1">
        <span className="eyebrow mb-1 block">Away</span>
        <select
          className="input"
          value={value.away}
          onChange={(e) => set({ away: e.target.value })}
        >
          {!value.away && <option value="">Pick a team</option>}
          {teams
            .filter((t) => t !== value.home)
            .map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
        </select>
      </label>

      {fixtureOptions.length > 0 && (
        <label className="min-w-[12rem] flex-1">
          <span className="eyebrow mb-1 block">Or pick a fixture</span>
          <select
            className="input"
            value=""
            onChange={(e) => {
              const f = fixtures.find(
                (x) => `${x.date}|${x.home}|${x.away}` === e.target.value
              );
              if (f) set({ home: f.home, away: f.away, date: f.date });
            }}
          >
            <option value="">Choose a fixture</option>
            {fixtureOptions.map((f) => (
              <option key={f.key} value={f.key}>
                {f.label}
              </option>
            ))}
          </select>
        </label>
      )}

      {value.home === value.away && value.home && (
        <p className="w-full text-sm text-red-ink">Pick two different teams.</p>
      )}
    </div>
  );
}
