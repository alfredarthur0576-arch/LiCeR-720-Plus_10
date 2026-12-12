"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

/**
 * BACKGROUND MUSIC - one looping track that keeps playing as you move around.
 *
 * WHY A PROVIDER RATHER THAN A COMPONENT ON EACH PAGE
 * The audio element is owned here, above the app shell, so it is never
 * unmounted by a route change. A player rendered inside a page would restart
 * the track every time you clicked a different nav item, which is the single
 * most annoying way this can be built.
 *
 * WHY THE FILENAME IS THE WHOLE METADATA LAYER
 * The tracks in web/public/music carry no ID3 tags, so tools/music_manifest.py
 * reads artist and title out of the filename and writes tracks.json. Nothing
 * here names a track: adding a file and re-running that script is the entire
 * workflow for changing the playlist.
 *
 * THE AUTOPLAY PROBLEM, AND WHY IT CANNOT BE SOLVED
 * Chrome, Edge, Safari and Firefox all refuse to start audible playback on a
 * page the user has not interacted with. That is a browser rule, not a
 * framework one, and nothing in this file works around it.
 *
 * So there are two honest cases. If you arrived through the passkey screen,
 * pressing Unlock was a real click, and the "music-unlocked" flag below lets
 * the player start with sound on its very first play(). If you came back to a
 * session that was already valid, no click has happened, play() is rejected,
 * and the player shows muted with an unmute button instead. That second case
 * is the one to expect on most visits.
 */

export type Track = {
  id: string;
  /** May be empty: a filename is not obliged to name the artist. */
  artist: string;
  title: string;
  file: string;
  src: string;
  bytes: number;
};

type MusicState = {
  tracks: Track[];
  index: number;
  current: Track | null;
  playing: boolean;
  /** True when the browser refused to start playback, so we fell back. */
  blocked: boolean;
  volume: number;
  muted: boolean;
  ready: boolean;
  play: () => void;
  pause: () => void;
  toggle: () => void;
  next: () => void;
  prev: () => void;
  select: (i: number) => void;
  setVolume: (v: number) => void;
  toggleMute: () => void;
};

const MusicContext = createContext<MusicState | null>(null);

const STORE = "licer-music";
const UNLOCKED = "music-unlocked";

/** The hand-off point inside a track, in seconds. */
const START_AT = 12;

function readStore() {
  if (typeof window === "undefined") return {};
  try {
    return JSON.parse(localStorage.getItem(STORE) || "{}") as Record<
      string,
      unknown
    >;
  } catch {
    return {};
  }
}

function writeStore(patch: Record<string, unknown>) {
  try {
    localStorage.setItem(STORE, JSON.stringify({ ...readStore(), ...patch }));
  } catch {
    /* private browsing, or the quota is full: the choice just won't persist */
  }
}

/** Marked by the passkey screen once the user has genuinely clicked Unlock. */
export function noteUnlockedGesture() {
  try {
    localStorage.setItem(UNLOCKED, "1");
  } catch {
    /* private browsing */
  }
}

export function hadUnlockedGesture(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return localStorage.getItem(UNLOCKED) === "1";
  } catch {
    return false;
  }
}

export function useMusic(): MusicState {
  const ctx = useContext(MusicContext);
  if (!ctx) throw new Error("useMusic must be used inside <MusicProvider>");
  return ctx;
}

export default function MusicProvider({
  children,
}: {
  children: React.ReactNode;
}) {
  const [tracks, setTracks] = useState<Track[]>([]);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [muted, setMuted] = useState(true);
  const [volume, setVolumeState] = useState(0.35);
  const [ready, setReady] = useState(false);
  /** Whether the user wants music at all. Defaults to yes. */
  const [enabled, setEnabled] = useState(true);
  const audio = useRef<HTMLAudioElement | null>(null);
  /** Set while a track change is in flight, so 'ended' cannot double-advance. */
  const advancing = useRef(false);
  /** One automatic start attempt per page load, not one per render. */
  const autoTried = useRef(false);

  // -- load the playlist ------------------------------------------------
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const res = await fetch("/music/tracks.json", { cache: "no-store" });
        if (!res.ok) throw new Error(String(res.status));
        const data = (await res.json()) as { tracks?: Track[] };
        if (!alive) return;
        const list = (data.tracks || []).filter(
          (t) => t && t.src && (t.title || t.artist)
        );
        setTracks(list);
        const saved = readStore();
        const savedId = typeof saved.id === "string" ? saved.id : null;
        const at = list.findIndex((t) => t.id === savedId);
        if (at >= 0) setIndex(at);
        if (typeof saved.volume === "number") {
          setVolumeState(Math.min(1, Math.max(0, saved.volume)));
        }
        if (saved.muted === false || saved.enabled === true) setMuted(false);
        // `enabled` is tri-state, and the default matters. Absent means the
        // user has never paused, which is the same as wanting music: the point
        // of the feature is that it starts by itself.
        setEnabled(saved.enabled !== false);
        if (saved.enabled === true) {
          // Only try for sound when a real click has happened.
          setBlocked(!hadUnlockedGesture());
        }
      } catch {
        if (alive) setTracks([]);
      } finally {
        if (alive) setReady(true);
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  // -- keep the element's volume in step --------------------------------
  useEffect(() => {
    const a = audio.current;
    if (!a) return;
    a.volume = volume;
    a.muted = muted;
  }, [volume, muted, tracks]);

  const current = tracks[index] || null;

  // -- start by itself once the playlist is known ------------------------
  // The whole point of the feature is that it begins on its own, and this is
  // the effect that does it. It was missing at first: the track loaded, sat at
  // the right offset, and stayed silent forever because nothing called play().
  //
  // If the browser refuses - no click has happened on this page load - `play()`
  // rejects and the player shows a button instead. That is the expected result
  // on a revisit with a live session, not a failure.
  useEffect(() => {
    if (!ready || !current || !enabled) return;
    if (autoTried.current) return;
    autoTried.current = true;
    const a = audio.current;
    if (!a) return;
    a.play().then(
      () => {
        setPlaying(true);
        setBlocked(false);
      },
      () => {
        setBlocked(true);
        setPlaying(false);
      }
    );
  }, [ready, current, enabled]);

  // -- seek into the track once its metadata is in ----------------------
  // The `src` is a React prop, not an assignment. Setting a.src by hand works
  // once and then silently breaks: React owns the attribute, and a later
  // render - which the setPlaying() below causes - wipes it back to empty. The
  // element was left with a src of "" and a duration of null, so playback could
  // never start. Letting React own src means it always matches the current track.
  useEffect(() => {
    const a = audio.current;
    if (!a || !current) return;
    if (a.dataset.trackId === current.id) return;
    a.dataset.trackId = current.id;
    // Metadata is not loaded yet on a fresh src, so the seek is deferred. A few
    // seconds in, so a track with a long instrumental opening does not play
    // silence - but never past its own length.
    const seek = () => {
      if (!a.duration || !isFinite(a.duration)) return;
      a.currentTime = Math.min(START_AT, Math.max(0, a.duration - 1));
    };
    a.addEventListener("loadedmetadata", seek, { once: true });
    if (playing) {
      a.play().catch(() => setBlocked(true));
    }
    return () => a.removeEventListener("loadedmetadata", seek);
    // `index` alone is the trigger: current is derived from it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [index, tracks]);

  // -- roll on to the next track when one ends ---------------------------
  useEffect(() => {
    const a = audio.current;
    if (!a) return;
    const onEnded = () => {
      if (advancing.current) return;
      advancing.current = true;
      setIndex((i) => (i + 1) % Math.max(1, tracks.length));
      // Cleared after the state change has had a chance to run the load.
      window.setTimeout(() => {
        advancing.current = false;
      }, 0);
    };
    a.addEventListener("ended", onEnded);
    return () => a.removeEventListener("ended", onEnded);
  }, [tracks.length]);

  // -- start on the first gesture the user makes ------------------------
  // Belt and braces alongside the unlock flag: any genuine click counts, so a
  // user who dismissed the lock screen some other way is not left in silence.
  // Unmuting at the same time is the point - the user is here because it was
  // silent, and answering with more silence would be absurd.
  useEffect(() => {
    if (!ready || !tracks.length) return;
    if (!blocked) return;
    const onGesture = () => {
      audio.current?.play().then(
        () => {
          setPlaying(true);
          setBlocked(false);
          setMuted(false);
        },
        () => setBlocked(true)
      );
    };
    window.addEventListener("pointerdown", onGesture, { once: true });
    window.addEventListener("keydown", onGesture, { once: true });
    return () => {
      window.removeEventListener("pointerdown", onGesture);
      window.removeEventListener("keydown", onGesture);
    };
  }, [ready, blocked, tracks.length]);

  const play = useCallback(() => {
    const a = audio.current;
    if (!a) return;
    setEnabled(true);
    a.play().then(
      () => {
        setPlaying(true);
        setBlocked(false);
        writeStore({ enabled: true });
      },
      () => {
        // Refused: the page has not been interacted with yet.
        setBlocked(true);
        setPlaying(false);
      }
    );
  }, []);

  const pause = useCallback(() => {
    audio.current?.pause();
    setPlaying(false);
    // Remembered, so a pause survives a reload. Otherwise the auto-start effect
    // would bring the music back the moment the page was reopened.
    setEnabled(false);
    writeStore({ enabled: false });
  }, []);

  const toggle = useCallback(() => {
    if (playing) pause();
    else play();
  }, [playing, play, pause]);

  const next = useCallback(() => {
    setIndex((i) => (i + 1) % Math.max(1, tracks.length));
  }, [tracks.length]);

  const prev = useCallback(() => {
    setIndex((i) => (i - 1 + Math.max(1, tracks.length)) % Math.max(1, tracks.length));
  }, [tracks.length]);

  const select = useCallback(
    (i: number) => {
      if (i < 0 || i >= tracks.length) return;
      setIndex(i);
    },
    [tracks]
  );

  const setVolume = useCallback((v: number) => {
    const n = Math.min(1, Math.max(0, v));
    setVolumeState(n);
    // Moving the slider off zero is an explicit "I want to hear this".
    if (n > 0) setMuted(false);
    writeStore({ volume: n });
  }, []);
  // -- remember the track, however it was reached -----------------------
  // Written from the state rather than from select(), because next() and prev()
  // change it too. Persisting only on an explicit pick from the list meant a
  // reload after skipping forward dropped back to the first track.
  useEffect(() => {
    if (!current) return;
    writeStore({ id: current.id });
  }, [current]);

  const toggleMute = useCallback(() => {
    setMuted((m) => {
      const nextMuted = !m;
      writeStore({ muted: nextMuted });
      return nextMuted;
    });
  }, []);

  const value = useMemo<MusicState>(
    () => ({
      tracks,
      index,
      current,
      playing,
      blocked,
      volume,
      muted,
      ready,
      play,
      pause,
      toggle,
      next,
      prev,
      select,
      setVolume,
      toggleMute,
    }),
    [
      tracks, index, current, playing, blocked, volume, muted, ready,
      play, pause, toggle, next, prev, select, setVolume, toggleMute,
    ]
  );

  return (
    <MusicContext.Provider value={value}>
      {children}
      {/* One element for the whole app, above the app shell so a route change
          never interrupts it. `src` is a prop rather than an assignment - see
          the seek effect for why that matters. `preload="metadata"` fetches
          headers only, so the other three tracks are not downloaded until they
          are about to play. */}
      {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
      <audio
        ref={audio}
        src={current?.src}
        loop={false}
        preload="metadata"
      />
    </MusicContext.Provider>
  );
}
