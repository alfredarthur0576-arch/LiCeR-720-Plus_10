"use client";

import { createContext, useContext, useEffect, useState } from "react";

/**
 * Which images the engine actually has on disk.
 *
 * The browser fetches /manifest.json once, then the crest and league-logo
 * components decide from it whether to draw a picture or an initials badge.
 * Without this, a page showing 200 clubs would fire 200 image requests and eat
 * 200 of them back as 404s for the clubs that were never downloaded.
 */
export type Manifest = {
  crests: Record<string, { w?: number | null; h?: number | null }>;
  leagues: Record<string, { w?: number | null; h?: number | null }>;
  leagueMeta: Record<
    string,
    {
      file?: string;
      name?: string;
      w?: number;
      h?: number;
      /** "tall" is real, not theoretical: Serie A's and Ligue 1's marks are
       *  portraits while the Premier League's is a wide wordmark. */
      shape?: "wide" | "tall" | "square";
      letters?: string;
      /** The logo is dark ink on transparent, so it needs a light plate behind
       *  it to be legible on this app's dark panels. Measured by
       *  tools/fetch_leagues.py and absent on older manifests, hence optional. */
      dark?: boolean;
      /** Measured contrast against the dark panel colour, for reference. */
      contrast?: number;
    }
  >;
};

const EMPTY: Manifest = { crests: {}, leagues: {}, leagueMeta: {} };

const Ctx = createContext<Manifest>(EMPTY);

export function ManifestProvider({ children }: { children: React.ReactNode }) {
  const [m, setM] = useState<Manifest>(EMPTY);

  useEffect(() => {
    let alive = true;
    fetch("/manifest.json", { cache: "no-cache" })
      .then((r) => (r.ok ? r.json() : EMPTY))
      .then((j) => {
        if (alive && j) setM({ crests: j.crests ?? {}, leagues: j.leagues ?? {}, leagueMeta: j.leagueMeta ?? {} });
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  return <Ctx.Provider value={m}>{children}</Ctx.Provider>;
}

export const useManifest = () => useContext(Ctx);

/** lower-case letters and digits only - must match licer/dataio.crest_slug. */
export const crestSlug = (name: string) => (name || "").toLowerCase().replace(/[^a-z0-9]/g, "");

export function initials(name: string) {
  const words = (name || "").match(/[A-Za-z0-9]+/g) || [];
  if (words.length >= 2) return (words[0]![0] + words[1]![0]).toUpperCase();
  return (words[0] ?? "?").slice(0, 3).toUpperCase();
}
