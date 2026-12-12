"use client";

import { useEffect, useState } from "react";
import { useMusic } from "@/components/MusicProvider";

/**
 * The music control, sitting in the sidebar above the theme toggle.
 *
 * Deliberately small. The one number that matters - what is playing - is on
 * screen, and the playlist is one click away, so the permanent footprint is a
 * title and four buttons.
 *
 * The muted state is not decoration. When the app is opened with a session that
 * is already valid there has been no click, so the browser refuses to start
 * sound, and this is where that shows and gets fixed.
 */
function Clock({ seconds }: { seconds: number }) {
  const s = Math.max(0, Math.floor(seconds));
  return (
    <span className="tabular-nums">
      {Math.floor(s / 60)}:{String(s % 60).padStart(2, "0")}
    </span>
  );
}

export default function MusicControl({ compact = false }: { compact?: boolean }) {
  const {
    tracks,
    index,
    current,
    playing,
    blocked,
    volume,
    muted,
    ready,
    toggle,
    next,
    prev,
    select,
    setVolume,
    toggleMute,
  } = useMusic();
  const [open, setOpen] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  // Elapsed time, for the one line of progress. Read from the element on an
  // interval rather than per-frame, which would be a lot of renders for a
  // progress bar nobody watches closely.
  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => {
      const a = document.querySelector("audio");
      if (a) setElapsed(a.currentTime || 0);
    }, 1000);
    return () => clearInterval(id);
  }, [playing, current]);

  if (!ready) return null;

  if (!tracks.length || !current) {
    if (compact) return null;
    return (
      <div className="rounded-xl border border-sidebar-hover bg-sidebar-hover px-4 py-2">
        <p className="text-micro text-sidebar-text">No music loaded</p>
        <p className="mt-1 text-micro text-sidebar-text/70">
          Put audio files in <span className="text-gold-ink">web/public/music</span>{" "}
          then run
        </p>
        <code className="mt-1 block break-all text-micro text-gold-ink">
          python tools/music_manifest.py
        </code>
      </div>
    );
  }

  // The narrow-window version. The sidebar is hidden below the md breakpoint,
  // so without this there is no way to pause the music at all on a small
  // screen - it keeps playing with no visible control.
  if (compact) {
    return (
      <div className="flex items-center gap-2">
        <button
          onClick={toggle}
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gold-ink text-[11px] text-panel"
          aria-label={playing ? "Pause music" : "Play music"}
          title={current.title}
        >
          {playing ? "❚❚" : "▶"}
        </button>
        <span className="min-w-0 flex-1 truncate text-micro text-muted">
          {current.title}
        </span>
        <button
          onClick={next}
          className="shrink-0 px-1 text-sm text-muted"
          aria-label="Next track"
        >
          ›
        </button>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-sidebar-hover bg-sidebar-hover px-3 py-2.5">
      <div className="flex items-center gap-2">
        <button
          onClick={toggle}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gold-ink text-sm text-sidebar transition-colors hover:opacity-90"
          title={playing ? "Pause" : "Play"}
          aria-label={playing ? "Pause music" : "Play music"}
        >
          {playing ? "❚❚" : "▶"}
        </button>

        <div className="min-w-0 flex-1">
          <p className="truncate text-xs font-semibold text-text">
            {current.title}
          </p>
          <p className="truncate text-micro text-sidebar-text">
            {current.artist || "unknown artist"}
          </p>
        </div>
      </div>

      <div className="mt-1.5 flex items-center gap-1.5">
        <button
          onClick={prev}
          className="rounded px-1 text-xs text-sidebar-text hover:text-text"
          title="Previous track"
          aria-label="Previous track"
        >
          ‹
        </button>
        <span className="flex-1 text-center text-micro tabular-nums text-sidebar-text">
          <Clock seconds={elapsed} />
        </span>
        <button
          onClick={next}
          className="rounded px-1 text-xs text-sidebar-text hover:text-text"
          title="Next track"
          aria-label="Next track"
        >
          ›
        </button>
      </div>

      <div className="mt-1.5 flex items-center gap-2">
        <button
          onClick={toggleMute}
          className="w-6 shrink-0 text-xs text-sidebar-text hover:text-text"
          title={muted ? "Unmute" : "Mute"}
          aria-label={muted ? "Unmute" : "Mute"}
        >
          {muted ? "🔇" : "🔊"}
        </button>
        <input
          type="range"
          min={0}
          max={100}
          value={Math.round(volume * 100)}
          onChange={(e) => setVolume(Number(e.target.value) / 100)}
          className="h-1 flex-1 cursor-pointer appearance-none rounded-full bg-sidebar-hover accent-gold-ink"
          aria-label="Volume"
        />
        <span className="w-7 shrink-0 text-right text-micro tabular-nums text-sidebar-text">
          {Math.round(volume * 100)}
        </span>
      </div>

      {blocked && (
        <button
          onClick={toggle}
          className="mt-2 w-full rounded-lg bg-gold-ink/90 px-2 py-1.5 text-micro font-semibold text-sidebar hover:opacity-90"
        >
          ▶ Play music
        </button>
      )}

      <button
        onClick={() => setOpen((o) => !o)}
        className="mt-1.5 w-full text-left text-micro text-sidebar-text hover:text-text"
        aria-expanded={open}
      >
        {open ? "▾" : "▸"} {tracks.length} track{tracks.length === 1 ? "" : "s"}
        {current.artist ? ` · ${index + 1}/${tracks.length}` : ""}
      </button>

      {open && (
        <ul className="mt-1 space-y-0.5">
          {tracks.map((t, i) => (
            <li key={t.id}>
              <button
                onClick={() => select(i)}
                className={`w-full rounded px-2 py-1 text-left text-micro transition-colors hover:bg-sidebar ${
                  i === index
                    ? "bg-sidebar text-gold-ink font-semibold"
                    : "text-sidebar-text"
                }`}
              >
                <span className="block truncate">{t.title}</span>
                {t.artist && (
                  <span className="block truncate text-sidebar-text/70">
                    {t.artist}
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
