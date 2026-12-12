export const pct = (p: number | null | undefined, digits = 1) =>
  p === null || p === undefined ? "-" : `${(p * 100).toFixed(digits)}%`;

export const odds = (p: number | null | undefined) =>
  p && p > 0.0005 ? (1 / p).toFixed(2) : "-";

export const num = (v: number | null | undefined, digits = 2, suffix = "") =>
  v === null || v === undefined ? "-" : `${v.toFixed(digits)}${suffix}`;

export const money = (v: number | null | undefined) =>
  v === null || v === undefined ? "-"
    : `${v < 0 ? "" : v > 0 ? "+" : ""}${v.toFixed(2)}`;

// crestSlug / initials moved to components/Manifest.tsx, next to the code that
// uses them and to the manifest that decides whether a picture exists at all.

export const shortDate = (iso: string) => {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
};

export const formTone = (ch: string) =>
  ch === "W" ? "text-green-ink" : ch === "D" ? "text-gold-ink" : ch === "L" ? "text-red-ink" : "text-faint";

/** Matches licer/markets.verdict so the two apps agree on wording. */
export function verdictText(e: number | null) {
  if (e === null) return "";
  if (e >= 0.05) return "Value";
  if (e > 0) return "Slight value";
  if (e > -0.03) return "About fair";
  return "Too short";
}
