"use client";

import { crestSlug, initials, useManifest } from "@/components/Manifest";

/**
 * A club crest, or an initials badge if that club has no picture on disk.
 *
 * The manifest decides, so a missing club never causes a failed request - it
 * just draws the badge straight away. That badge is the honest fallback: it is
 * obviously "no picture yet" rather than a wrong crest.
 */
export default function Crest({
  team,
  size = 28,
  className = "",
}: {
  team: string;
  size?: number;
  className?: string;
}) {
  const m = useManifest();
  const slug = crestSlug(team);
  const known = slug in m.crests;
  const box = { width: size, height: size };

  if (!known) {
    return (
      <span
        aria-label={team}
        title={team}
        className={`inline-flex shrink-0 items-center justify-center rounded-full border-2 border-on-gold bg-gold font-bold text-on-gold ${className}`}
        style={{ ...box, fontSize: Math.max(9, Math.round(size * 0.36)) }}
      >
        {initials(team)}
      </span>
    );
  }

  return (
    // A plain <img> rather than next/image: these are files the engine already
    // resized to 128px on disk, and Next's optimiser would re-do that work.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={`/crest/${encodeURIComponent(slug)}`}
      alt={team}
      title={team}
      width={size}
      height={size}
      loading="lazy"
      decoding="async"
      className={`shrink-0 object-contain ${className}`}
      style={box}
    />
  );
}
