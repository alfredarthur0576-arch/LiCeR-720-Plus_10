"use client";

/** Probability meter. Rounded, thin, and the value sits on the fill rather than
 *  beside it, which is what the desktop app settled on after trying both. */
export default function ProbBar({
  value,
  tone = "gold",
  label,
  className = "",
}: {
  value: number;
  tone?: "gold" | "green" | "red";
  label?: string;
  className?: string;
}) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  const fill =
    tone === "green" ? "bg-green" : tone === "red" ? "bg-red" : "bg-gold";
  return (
    <div
      className={`relative h-4 w-full overflow-hidden rounded-full bg-panel-2 ${className}`}
      role="meter"
      aria-valuenow={Math.round(pct)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label || `${pct.toFixed(1)} percent`}
    >
      <div
        className={`h-full rounded-full transition-[width] duration-500 ease-out ${fill}`}
        style={{ width: `${pct}%` }}
      />
      <span className="absolute inset-0 flex items-center justify-center text-micro font-extrabold text-on-gold">
        {`${pct.toFixed(1)}%`}
      </span>
    </div>
  );
}
