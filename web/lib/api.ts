/**
 * Thin wrapper over the Python server.
 *
 * The session token lives in an httpOnly cookie set by the server, so it is
 * never readable from JavaScript - which is the point: an XSS bug cannot walk
 * the API. `credentials: "include"` is therefore enough and no token is stored
 * in localStorage.
 */

import type {
  Analysis,
  BacktestResult,
  Bet,
  Fixture,
  LiveMatch,
  BatchAi,
  LiveStats,
  NewBet,
  Prediction,
  Quota,
  ResultRow,
  Settings,
  SettingsPatch,
  Stats,
  TableData,
  AiPayload,
  SlipsResponse,
  TipsResponse,
  OddsBoard,
  Scorecard,
} from "./types";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
  /** 401 means the passkey is needed, not that something went wrong. */
  get isLocked() {
    return this.status === 401;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        ...(init.headers || {}),
      },
    });
  } catch {
    throw new ApiError(
      0,
      "Could not reach the LiCeR server. Is it still running? (python server/app.py)"
    );
  }
  if (!res.ok) {
    let detail = res.statusText || `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* keep the status text */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const get = <T,>(p: string) => request<T>(p);
const post = <T,>(p: string, body?: unknown) =>
  request<T>(p, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
const del = <T,>(p: string) => request<T>(p, { method: "DELETE" });

export const api = {
  health: () => get<{ ok: boolean; leagues: number; matches: number }>("/api/health"),

  // -- lock ----------------------------------------------------------
  lockStatus: () => get<{ hasPasskey: boolean; secondsLocked: number }>("/api/lock/status"),
  unlock: (passkey: string) => post<{ ok: boolean }>("/api/lock/verify", { passkey }),
  setPasskey: (passkey: string) => post<{ ok: boolean }>("/api/lock/set", { passkey }),
  logout: () => post<{ ok: boolean }>("/api/lock/logout"),

  // -- reference -----------------------------------------------------
  leagues: () =>
    get<
      Array<{
        div: string;
        name: string;
        last: string;
        /** Results held in the historical database - not what a slip can use. */
        matches: number;
        /** Fixtures still to come, i.e. what a slip could actually be built from. */
        upcoming: number;
        cup: boolean;
      }>
    >("/api/leagues"),
  teams: (div: string) =>
    get<{ teams: string[]; fixtures: Fixture[] }>(`/api/teams?div=${encodeURIComponent(div)}`),
  fixtures: (div = "") =>
    get<Fixture[]>(`/api/fixtures?div=${encodeURIComponent(div)}`),
  /** Bet slips built from the upcoming fixtures. `sizes` are leg counts. */
  slips: (div = "", sizes = "5,18,30") =>
    get<SlipsResponse>(
      `/api/slips?div=${encodeURIComponent(div)}&sizes=${encodeURIComponent(sizes)}`
    ),
  /** Daily Tips: one slip per target TOTAL price. Empty targets = the app's own
   *  set (10, 20, 100), each with its own leg-count range. `div` narrows the
   *  slips to one competition - "Champions League this week" is a request the
   *  engine can serve, and it is a different set of matches from the whole
   *  calendar, so it has to be asked for explicitly. */
  tips: (targets = "", days = 0, div = "") =>
    get<TipsResponse>(
      `/api/tips?targets=${encodeURIComponent(targets)}${days ? `&days=${days}` : ""}${div ? `&div=${encodeURIComponent(div)}` : ""}`
    ),
  /** Market Analysis: every upcoming match with the model's price per market. */
  oddsBoard: (div = "") =>
    get<OddsBoard>(`/api/odds-board?div=${encodeURIComponent(div)}`),
  /** Results & Picks: finished matches with each prediction ticked or crossed. */
  scorecard: (div = "", days = 30, limit = 60) =>
    get<Scorecard>(
      `/api/scorecard?div=${encodeURIComponent(div)}&days=${days}&limit=${limit}`
    ),
  results: (div = "", n = 20) =>
    get<ResultRow[]>(`/api/results?div=${encodeURIComponent(div)}&n=${n}`),

  // -- model ---------------------------------------------------------
  predict: (div: string, home: string, away: string, date = "") =>
    get<Prediction>(
      `/api/predict?div=${encodeURIComponent(div)}&home=${encodeURIComponent(
        home
      )}&away=${encodeURIComponent(away)}&date=${encodeURIComponent(date)}`
    ),
  analysis: (div: string, home: string, away: string) =>
    get<Analysis>(
      `/api/analysis?div=${encodeURIComponent(div)}&home=${encodeURIComponent(
        home
      )}&away=${encodeURIComponent(away)}`
    ),
  table: (div: string) => get<TableData>(`/api/table?div=${encodeURIComponent(div)}`),
  modelCheck: (div = "") => get<BacktestResult>(`/api/modelcheck?div=${encodeURIComponent(div)}`),

  // -- history -------------------------------------------------------
  history: (status = "") => get<{ bets: Bet[]; stats: Stats }>(`/api/history?status=${status}`),
  addBet: (b: NewBet) => post<{ id: number }>("/api/history", b),
  settleBet: (id: number, status: string) => post<{ ok: boolean }>("/api/history/settle", { id, status }),
  autoSettle: () => post<{ settled: number }>("/api/history/auto-settle"),
  deleteBet: (id: number) => del<{ ok: boolean }>(`/api/history/${id}`),

  // -- settings ------------------------------------------------------
  settings: () => get<Settings>("/api/settings"),
  saveSettings: (p: Partial<SettingsPatch>) => post<Settings>("/api/settings", p),
  setKey: (which: "ai" | "live", value: string) =>
    post<{ ok: boolean; configured: boolean }>(`/api/settings/key/${which}`, { value }),
  reloadData: () => post<{ ok: boolean; files: string[]; problems: string[] }>("/api/settings/reload"),
  quota: () => get<Quota>("/api/quota"),

  // -- ai ------------------------------------------------------------
  aiAnalyse: (div: string, home: string, away: string, matchDate = "", force = false) =>
    post<{ payload: AiPayload; cached: boolean }>("/api/ai/analyse", {
      div,
      home,
      away,
      matchDate,
      force,
    }),
  aiTest: () => post<{ ok: boolean; message: string }>("/api/ai/test"),
  /**
   * One AI call over every pick at or above a confidence threshold. Separate
   * from aiAnalyse because the useful question for a SET is correlation -
   * an accumulator pays only if every leg wins - which the single-match panel
   * is not prompted to consider at all.
   */
  aiBatch: (threshold = 0.8, markets: string[] = [], force = false) =>
    post<BatchAi>(
      `/api/ai/batch?threshold=${threshold}` +
        (markets.length
          ? `&groups=${encodeURIComponent(markets.join(","))}`
          : "") +
        (force ? "&force=1" : "")
    ),

  // -- live ----------------------------------------------------------
  live: () => get<{ matches: LiveMatch[]; lastError: string; lastChecked: string }>("/api/live"),
  /**
   * Is the live key working, and what does it actually see? The Live Scores page
   * cannot answer this on its own: with no key it returns an empty list and an
   * empty error, which looks identical to a day with no football on.
   */
  liveTest: () => post<{ ok: boolean; message: string }>("/api/live/test"),
  /**
   * Record the results of matches already played on a date. One request for
   * the whole day. Needed because the live poll only notices a fixture going
   * FT while it is watching - so anything finished before the key was added is
   * never recorded on its own.
   */
  liveBackfill: (date: string) =>
    post<{ ok: boolean; message: string; saved: number; skipped: number }>(
      `/api/live/backfill?date=${encodeURIComponent(date)}`
    ),
  /**
   * Live matches WITH their team statistics. The detail costs one API request
   * per match against a 100-a-day free allowance, so the server fetches each
   * stage once and reuses it. `refresh` forces a refetch and spends allowance.
   */
  liveStats: (refresh = false) =>
    get<LiveStats>(`/api/live/stats${refresh ? "?refresh=1" : ""}`),
};
