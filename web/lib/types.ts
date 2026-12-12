/** Shapes returned by the Python server. Kept deliberately close to what the
 *  engine actually produces so nothing has to be invented on the client. */

export type Fixture = {
  div: string;
  date: string;
  time: string;
  home: string;
  away: string;
};

/** One selection on one upcoming match. */
export type SlipLeg = {
  div: string;
  league: string;
  date: string;
  time: string;
  home: string;
  away: string;
  group: string;
  code: string;
  selection: string;
  label: string;
  /** The model's probability that this leg lands, 0-1. */
  prob: number;
  odds: number;
  /** True when that odds figure is a real bookmaker price, false when it is
   *  the model's own fair price (1 / probability). */
  priced: boolean;
  edge: number | null;
  verdict: string;
};

/** A set of legs with the combined price. */
export type Slip = {
  legs: SlipLeg[];
  n: number;
  combined_odds: number;
  implied_prob: number | null;
  model_prob: number;
  all_priced: boolean;
  best_edge: number | null;
};

export type SlipsResponse = {
  slips: Slip[];
  requested: number[];
  fixtures: number;
  min_odds: number;
  priced: boolean;
  note: string;
};

/** A slip built to a total price, as in the Daily Tips section. */
export type Tip = Slip & {
  /** The price the slip was built to reach, e.g. 10 or 2000. */
  target: number;
  /** The competitions the slip draws from. */
  leagues: string[];
  /** The acceptable leg count, [min, max]; max is null for "or more". */
  leg_range: [number, number | null] | null;
  /** Shorter than its own range, because the competition could not supply one. */
  relaxed?: boolean;
  /** The shortest leg price this slip was allowed to use. */
  min_leg_odds: number | null;
  per_leg_low: number | null;
  per_leg_high: number | null;
};

/** One remembered slip, and whether it paid. */
export type SlipRecord = {
  sig: string;
  /** The day it was handed out. */
  built: string;
  target: number;
  legs: number;
  combined: number;
  modelProb: number | null;
  legRange: [number, number | null] | null;
  picks: {
    div: string;
    league: string;
    date: string;
    home: string;
    away: string;
    group: string;
    code: string;
    selection: string;
    label: string;
    odds: number;
    prob: number;
    /**
     * Won / lost / pending, decided once the match has a result. "pending" here
     * deliberately covers two different situations - the match has not been
     * played yet, and it was played but the file carries none of the columns
     * this market needs - because neither can be shown as correct.
     */
    status?: "won" | "lost" | "pending";
    /** The final score, when it is what settled the leg. */
    score?: string;
  }[];
  /**
   * "won", "lost" or "pending". Pending is the normal state: the slip was built
   * from matches that have not been played yet, and the results have to be
   * downloaded before anything can be scored.
   */
  status: "won" | "lost" | "pending";
  won: number;
  lost: number;
  /** Legs with no result available yet. */
  unsettled: number;
  settledOn: string | null;
};

/** Why a requested price could not be built, so the page can say which. */
export type MissingTarget = {
  target: number;
  /** Fewest separate matches that shape needs. */
  minLegs: number;
  /** How many matches with priced legs actually exist. */
  matchesAvailable: number;
};

export type TipsResponse = {
  slips: Tip[];
  /** Total prices asked for, in order. */
  targets: number[];
  /** Asked for but not reachable from the current fixtures. */
  missing: (number | MissingTarget)[];
  fixtures: number;
  min_odds: number;
  priced: boolean;
  /** Every slip the app has handed out, settled ones first. */
  history: SlipRecord[];
  historySummary: {
    total: number;
    won: number;
    lost: number;
    pending: number;
    note: string;
  };
  note: string;
};

/** One selection on a match, as listed on the Market Analysis page. */
export type BoardPick = {
  /** The market line, e.g. "1X2" or "OU2.5". Several rows share one. */
  code: string;
  /** Which choice within that line, e.g. "Over" or "1X". Unique per row. */
  selection: string;
  label: string;
  prob: number;
  odds: number;
  priced: boolean;
  edge: number | null;
  verdict: string;
};

/** One upcoming match with every market the model prices for it. */
export type BoardMatch = {
  div: string;
  league: string;
  date: string;
  time: string;
  home: string;
  away: string;
  /** Keyed by market group, e.g. "Match Result". */
  markets: Record<string, BoardPick[]>;
  confidence: number;
  total_odds: number;
};

export type OddsBoard = {
  matches: BoardMatch[];
  count: number;
  priced: boolean;
};

/** One settled prediction: a tick or a cross against the real result. */
export type ScoredPick = {
  group: string;
  code: string;
  selection: string;
  label: string;
  /** The model's own probability, e.g. 0.62 for 62%. */
  prob: number | null;
  result: "Won" | "Lost";
};

/** What the match actually produced, where the data records it. */
export type MatchActual = {
  shots: number | null;
  onTarget: number | null;
  bookings: number | null;
  corners: number | null;
  btts: boolean;
  goals: number;
};

export type ScoredMatch = {
  div: string;
  league: string;
  date: string;
  home: string;
  away: string;
  score: string;
  halfTime: string | null;
  /** Every priced prediction, ticked or crossed. */
  picks: ScoredPick[];
  /** One per market: the selection the model rated highest. */
  scored: ScoredPick[];
  won: number;
  lost: number;
  skipped: number;
  hitRate: number | null;
  topPickWon: boolean | null;
  actual: MatchActual;
};

export type GroupScore = {
  group: string;
  won: number;
  lost: number;
  hitRate: number | null;
};

export type Scorecard = {
  matches: ScoredMatch[];
  count: number;
  won: number;
  lost: number;
  /** Predictions the data cannot settle, e.g. shots for a Danish match. */
  undecidable: number;
  skippedNoResult: number;
  listedPicks: number;
  scoredPicks: number;
  hitRate: number | null;
  /** Hit rate on the single most confident pick per match. */
  topPickRate: number | null;
  byGroup: GroupScore[];
  note: string;
};

export type League = {
  div: string;
  name: string;
  last: string;
  matches: number;
  cup: boolean;
};

export type ResultRow = {
  date: string;
  home: string;
  away: string;
  hg: number;
  ag: number;
};

export type PredRow = {
  group: string;
  code: string;
  sel: string;
  label: string;
  prob: number;
};

export type Prediction = {
  home: string;
  away: string;
  div: string;
  league: string;
  matchDate?: string;
  lam_h: number;
  lam_a: number;
  p_home: number;
  p_draw: number;
  p_away: number;
  p_btts: number;
  p_over25: number;
  /** null when the league's CSV has no corner / card columns (Denmark and
   *  Switzerland use the older layout, which carries scores and odds only).
   *  The engine sends null rather than a number it cannot stand behind. */
  exp_corners: number | null;
  exp_cards: number | null;
  confidence: "High" | "Medium" | "Low" | string;
  known_home: boolean;
  known_away: boolean;
  n_home: number;
  n_away: number;
  rows: PredRow[];
  top_scores: Array<[string, number]>;
  pmf_corners?: number[] | null;
  pmf_cards?: number[] | null;
};

export type Profile = {
  matches: number;
  w: number;
  d: number;
  l: number;
  form: string;
  gf: number | null;
  ga: number | null;
  shots_for: number | null;
  sot_for: number | null;
  shots_against: number | null;
  corners_for: number | null;
  corners_against: number | null;
  cards: number | null;
  xg_for: number | null;
  xg_against: number | null;
  btts_pct: number | null;
  over25_pct: number | null;
  clean_pct: number | null;
};

export type RecentRow = {
  date: string;
  venue: "H" | "A";
  opp: string;
  score: string;
  res: "W" | "D" | "L";
};

export type Analysis = {
  home: string;
  away: string;
  league: string;
  profiles: { home: Profile; away: Profile };
  ratings: Record<string, { attack: number; defence: number; played: number }>;
  recent: { home: RecentRow[]; away: RecentRow[] };
  h2h: Array<{ date: string; home: string; away: string; score: string }>;
};

export type TableRow = {
  team: string;
  p: number;
  w: number;
  d: number;
  l: number;
  gf: number;
  ga: number;
  gd: number;
  pts: number;
  form: string;
};

export type TableData = { league: string; rows: TableRow[]; cup: boolean };

export type Bet = {
  id: number;
  created_at: string;
  div: string;
  league: string;
  home: string;
  away: string;
  match_date: string;
  market_code: string;
  market: string;
  selection: string;
  label: string;
  model_prob: number;
  odds: number | null;
  stake: number;
  status: "Pending" | "Won" | "Lost" | "Void" | string;
  result: string | null;
  profit: number;
};

export type NewBet = {
  div: string;
  league: string;
  home: string;
  away: string;
  matchDate: string;
  code: string;
  group: string;
  selection: string;
  label: string;
  prob: number;
  odds: number | null;
  stake: number;
};

export type Stats = {
  total: number;
  won: number;
  lost: number;
  pending: number;
  settled: number;
  hit_rate: number;
  staked: number;
  profit: number;
  roi: number;
  by_market: Record<string, { n: number; won: number; profit: number }>;
};

export type BacktestResult = {
  matches?: number;
  x12?: Record<string, number>;
  value_x12?: Record<string, { bets: number; won: number; profit: number; roi: number }>;
  meta?: Record<string, unknown>;
  plainEnglish?: string[];
  [k: string]: unknown;
};

export type AiItem = { text: string; verified: boolean };

export type AiPayload = {
  verdict: string;
  points: AiItem[];
  risks: AiItem[];
  context: AiItem[];
  confidence: string;
  structured: boolean;
  model: string;
  match: string;
  at: string;
};

export type Quota = {
  ok: boolean;
  used?: number | null;
  limit?: number | null;
  remaining?: number | null;
  credits?: number | null;
};

/** One pick handed to the batch AI, as it actually appears in a slip. */
export type BatchPick = {
  div: string;
  league: string;
  date: string;
  home: string;
  away: string;
  market: string;
  code: string;
  selection: string;
  odds: number;
  modelProbability: number;
};

export type BatchAi = {
  payload: {
    headline: string;
    correlation: string;
    blindSpots: string;
    theMaths: string;
    concentration: string;
    bottomLine: string;
    model?: string;
  } | null;
  cached: boolean;
  count: number;
  shown?: number;
  /** Markets explicitly asked for; empty means "whatever is on the slips". */
  groups?: string[];
  source?: string;
  /** How many candidate legs existed before the cap was applied. */
  available?: number;
  threshold: number;
  picks?: BatchPick[];
  message?: string;
};

/** One live statistic line: possession, shots, cards and so on. */
export type LiveStat = {
  key: string;
  label: string;
  /** null means the provider did not report it, which is not the same as zero. */
  home: number | null;
  away: number | null;
  suffix: string;
};

export type LiveMatch = {
  id: number;
  minute?: number | null;
  status?: string;
  home: string;
  away: string;
  home_goals?: number | null;
  away_goals?: number | null;
  competition?: string;
  date?: string;
  div: string;
  /** Present only from /api/live/stats, and only when the provider reported it. */
  stats?: LiveStat[];
};

export type LiveStats = {
  matches: LiveMatch[];
  lastError: string;
  lastChecked: string;
  /** Statistics served from the cache rather than re-fetched. */
  cached: number;
  /** Statistics actually requested this time, which cost daily allowance. */
  fetched: number;
};

export type Settings = {
  idleMinutes: number;
  defaultStake: number;
  darkMode: boolean;
  leagues: Record<string, { name: string; loaded: boolean }>;
  files: string[];
  problems: string[];
  live: {
    enabled: boolean;
    configured: boolean;
    pollMinutes: number;
    lastError: string;
  };
  ai: {
    enabled: boolean;
    configured: boolean;
    keySource: "environment" | "settings" | "none" | string;
    envFile: string;
    envFileFound: boolean;
    model: string;
    fallbackModel: string;
    models: Array<{ id: string; label: string }>;
    webSearch: boolean;
    dailyBudget: number;
    usedToday: number;
  };
};

export type SettingsPatch = Partial<{
  idleMinutes: number;
  defaultStake: number;
  darkMode: boolean;
  liveEnabled: boolean;
  livePollMinutes: number;
  aiEnabled: boolean;
  aiModel: string;
  aiFallbackModel: string;
  aiWebSearch: boolean;
  aiDailyBudget: number;
}>;
