"use client";

import { useManifest } from "@/components/Manifest";

/**
 * A competition logo, sized so that a wide wordmark and a circular badge sit
 * side by side without one of them looking wrong.
 *
 * Competition logos are not square: the Premier League's is a wide wordmark,
 * the Bundesliga's is a circle, Serie A's is a shield. So nothing is forced into
 * a fixed box - each is drawn at a fixed *height* with the width following the
 * logo's own aspect ratio, which the manifest records. That keeps a wordmark
 * readable instead of crushing it into a square.
 *
 * If the engine has no logo for a competition, it falls back to the app's own
 * roundel badge, so this never renders as a gap.
 *
 * A logo the engine has flagged as dark ink gets a light plate behind it, or it
 * would be invisible on the dark background. See the note at the bottom.
 */
export default function LeagueLogo({
  div,
  height = 20,
  maxWidth = 120,
  className = "",
}: {
  div: string;
  height?: number;
  maxWidth?: number;
  className?: string;
}) {
  const m = useManifest();
  const entry = m.leagueMeta?.[div];
  const hasFile = div in m.leagues;
  const letters = entry?.letters || div;

  if (!hasFile) {
    // The in-house roundel. Same shape as the old competition strip, so a
    // missing logo looks like a deliberate badge rather than a broken image.
    const size = height * 1.25;
    return (
      <span
        aria-label={letters}
        title={entry?.name || div}
        className={`inline-flex shrink-0 items-center justify-center rounded-full border border-on-gold bg-gold font-bold text-on-gold ${className}`}
        style={{ height: size, width: size, fontSize: Math.max(7, height * 0.38) }}
      >
        {letters.slice(0, 3)}
      </span>
    );
  }

  // The width is worked out from the logo's real aspect ratio rather than left
  // to CSS. A wide wordmark with a fixed height plus a CSS max-width would be
  // squashed the moment the max-width applied, because the height is explicit -
  // so the picture would end up distorted rather than scaled down.
  const aspect = entry?.w && entry?.h ? entry.w / entry.h : 1;
  const width = Math.min(height * aspect, maxWidth);

  // Most competition marks are one dark colour on a transparent background, and
  // on this app's dark panels they do not merely look flat - they disappear.
  // Measured against the panel colour, the Champions League logo came out at a
  // contrast ratio of 1.13:1 and Süper Lig's at 1.02:1, where 1.0 is invisible.
  // fetch_leagues.py measures the ink at download time and records it as
  // "dark", so exactly the marks that need help get a light plate behind them
  // and the five that are already legible (Serie A, La Liga, Bundesliga,
  // Primeira Liga, Scottish) stay clean.
  const needsPlate = entry?.dark === true;

  const logo = (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={`/league/${encodeURIComponent(div)}`}
      alt={entry?.name || div}
      title={entry?.name || div}
      style={{ height: width / aspect, width }}
      className={`shrink-0 ${needsPlate ? "rounded-[3px]" : ""} ${className}`}
    />
  );

  if (!needsPlate) return logo;

  // The plate is sized to the logo plus a little breathing room, and keeps the
  // logo's own aspect ratio so nothing is distorted by the padding.
  const padX = Math.max(2, Math.round(height * 0.18));
  const padY = Math.max(2, Math.round(height * 0.14));
  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center rounded-[5px] bg-neutral-100 ring-1 ring-black/15 ${className}`}
      style={{ paddingLeft: padX, paddingRight: padX, paddingTop: padY, paddingBottom: padY }}
    >
      {logo}
    </span>
  );
}
