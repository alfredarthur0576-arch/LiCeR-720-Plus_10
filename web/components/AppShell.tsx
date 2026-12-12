"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactElement } from "react";

import { api, ApiError } from "@/lib/api";
import MusicControl from "@/components/MusicControl";

/** The same eight marks the desktop app draws in QPainter, as inline SVG so they
 *  inherit currentColor and need no icon dependency. */
const ICONS: Record<string, ReactElement> = {
  dashboard: (
    <>
      <rect x="3" y="3" width="7.5" height="7.5" rx="2" />
      <rect x="13.5" y="3" width="7.5" height="7.5" rx="2" />
      <rect x="3" y="13.5" width="7.5" height="7.5" rx="2" />
      <rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2" />
    </>
  ),
  predictions: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7.4 16.3 9.7v4.6L12 16.6 7.7 14.3V9.7z" />
    </>
  ),
  analysis: (
    <>
      <rect x="3" y="15" width="4.5" height="6" rx="1.6" />
      <rect x="9.75" y="9" width="4.5" height="12" rx="1.6" />
      <rect x="16.5" y="3" width="4.5" height="18" rx="1.6" />
    </>
  ),
  history: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 6.5V12l4 2" />
    </>
  ),
  modelcheck: (
    <>
      <rect x="3" y="5" width="18" height="15" rx="2.5" />
      <path d="M6.5 16 9.5 12.5l3 2.5L18 9" />
    </>
  ),
  settings: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 4.5v2M12 17.5v2M4.5 12h2M17.5 12h2M6.7 6.7l1.4 1.4M15.9 15.9l1.4 1.4M17.3 6.7l-1.4 1.4M8.1 15.9l-1.4 1.4" />
    </>
  ),
  /** A list of matches - three rows with the middle one picked out. */
  matches: (
    <>
      <rect x="3" y="4.5" width="18" height="4.5" rx="1.5" />
      <rect x="3" y="14.5" width="18" height="4.5" rx="1.5" />
      <path d="M6.5 11.8h4.2M13.3 11.8h4.2" />
    </>
  ),
  /** A slip: a price with an upward tick beside it. */
  slips: (
    <>
      <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
      <path d="M7 15.5l3.4-3.4 2.6 2.6L17.5 10" />
      <path d="M14.4 10h3.1v3.1" />
    </>
  ),
  /** A tick and a cross - predictions marked against a result. */
  ticks: (
    <>
      <path d="M4 12.5l4 4 7.5-9" />
      <path d="M13 19l7-7" />
    </>
  ),
  /** A ball on a pitch - live scores. */
  live: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7.5l3.2 2.3-1.2 3.8h-4L8.8 9.8z" />
      <path d="M12 3v4.5M3.6 9.5l4.1 1.6M20.4 9.5l-4.1 1.6M7 20l3.4-3M17 20l-3.4-3" />
    </>
  ),
};

export const NAV = [
  { href: "/", label: "Dashboard", icon: "dashboard" },
  { href: "/predictions", label: "Predictions", icon: "predictions" },
  // The slips used to sit on the Dashboard itself, which pushed the standings
  // and the honesty note a full screen down. They have their own page now, with
  // the per-match market breakdown next to them.
  { href: "/daily-tips", label: "Daily Tips", icon: "slips" },
  { href: "/all-matches", label: "Market Analysis", icon: "matches" },
  { href: "/results-picks", label: "Results & Picks", icon: "ticks" },
  { href: "/live-scores", label: "Live Scores", icon: "live" },
  { href: "/analysis", label: "Analysis", icon: "analysis" },
  { href: "/history", label: "History", icon: "history" },
  { href: "/model-check", label: "Model Check", icon: "modelcheck" },
  { href: "/settings", label: "Settings", icon: "settings" },
];

function Icon({ name }: { name: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="shrink-0"
    >
      {ICONS[name]}
    </svg>
  );
}

function Wordmark() {
  return (
    <div className="flex flex-col items-center gap-1 pt-1">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/logo.png" alt="" width={92} height={92} className="rounded-full" />
      <span className="text-xl font-extrabold tracking-tight text-gold-ink">LiCeR-720+</span>
      <span className="-mt-1 text-micro text-sidebar-text">Football analysis</span>
    </div>
  );
}

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [dark, setDark] = useState<boolean | null>(null);
  const [quota, setQuota] = useState<string>("");
  const onLockPage = pathname === "/lock";

  // One place decides whether this session is usable. A 401 means no passkey
  // has been entered, and every screen would otherwise sit there showing zeros
  // with no explanation, so the whole app funnels to /lock instead.
  useEffect(() => {
    if (onLockPage) return;
    let alive = true;
    (async () => {
      try {
        const s = await api.settings();
        if (!alive) return;
        setDark(s.darkMode);
        try {
          localStorage.setItem("licer-theme", s.darkMode ? "dark" : "light");
        } catch {
          /* private browsing */
        }
        const b = s.ai.dailyBudget;
        setQuota(s.ai.usedToday > 0 ? `AI ${s.ai.usedToday}${b ? `/${b}` : ""} today` : "");
      } catch (e) {
        if (!alive) return;
        if (e instanceof ApiError && e.isLocked) router.replace("/lock");
      }
    })();
    return () => {
      alive = false;
    };
  }, [onLockPage, router]);

  useEffect(() => {
    if (dark === null) return;
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  const toggle = async () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    // Read by the inline boot script in layout.tsx, so a reload does not flash
    // the wrong theme before React hydrates.
    try {
      localStorage.setItem("licer-theme", next ? "dark" : "light");
    } catch {
      /* private browsing */
    }
    try {
      await api.saveSettings({ darkMode: next });
    } catch {
      // A failed save only means the choice will not persist; the toggle itself
      // has already been applied above.
    }
  };

  // The passkey screen is a single centred card, so the chrome is hidden there.
  if (onLockPage) {
    return <main className="min-h-screen">{children}</main>;
  }

  return (
    <div className="flex min-h-screen bg-bg">
      {/* -- sidebar (desktop) -- */}
      {/* overflow-y-auto: h-screen plus a flex column clips whatever is too
          tall, and adding the music control is what made the theme toggle
          unreachable below a 600px-tall window. The playlist disclosure makes
          it taller still, so the sidebar has to scroll. */}
      <aside className="no-print sticky top-0 hidden h-screen w-60 shrink-0 flex-col overflow-y-auto border-r border-border/60 bg-sidebar px-4 py-5 md:flex">
        <Wordmark />
        <div className="tricolour mx-2 my-4 h-9 w-[3px] rounded-full" aria-hidden="true" />
        <nav className="flex flex-col gap-1">
          {NAV.map((n) => {
            const active = pathname === n.href;
            return (
              <Link
                key={n.href}
                href={n.href}
                className={`nav-link ${active ? "nav-link-active" : ""}`}
                aria-current={active ? "page" : undefined}
              >
                <Icon name={n.icon} />
                {n.label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-auto space-y-3 pt-6">
          {quota ? <p className="px-4 text-micro text-sidebar-text">{quota}</p> : null}
          <MusicControl />
          <button
            onClick={toggle}
            className="w-full rounded-xl border border-sidebar-hover bg-sidebar-hover px-4 py-2 text-left text-sm font-semibold text-sidebar-text transition-colors hover:text-text"
          >
            {dark ? "☀  Light mode" : "☾  Dark mode"}
          </button>
        </div>
      </aside>

      {/* -- content -- */}
      <div className="flex min-w-0 flex-1 flex-col pb-16 md:pb-0">
        <header className="no-print sticky top-0 z-20 flex flex-wrap items-center gap-3 border-b border-border bg-panel/80 px-4 py-3 backdrop-blur md:hidden">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.png" alt="" width={30} height={30} className="rounded-full" />
          <span className="font-extrabold text-gold-ink">LiCeR-720+</span>
          <span className="ml-auto text-micro text-faint">{quota}</span>
          {/* The sidebar, and with it the full music control, is hidden below
              the md breakpoint. Without this the music would keep playing on a
              narrow window with nothing on screen able to stop it. */}
          <div className="w-full">
            <MusicControl compact />
          </div>
          <button onClick={toggle} className="btn btn-ghost px-3 py-1.5 text-sm">
            {dark ? "☀" : "☾"}
          </button>
        </header>
        <main className="min-w-0 flex-1 px-4 py-5 md:px-7 md:py-6">{children}</main>
      </div>

      {/* -- bottom nav (mobile) -- */}
      <nav className="no-print fixed inset-x-0 bottom-0 z-30 flex justify-around border-t border-border bg-panel/95 py-1.5 backdrop-blur md:hidden">
        {NAV.map((n) => {
          const active = pathname === n.href;
          return (
            <Link
              key={n.href}
              href={n.href}
              aria-current={active ? "page" : undefined}
              className={`flex flex-1 flex-col items-center gap-0.5 rounded-lg px-1 py-1.5 text-micro ${
                active ? "font-extrabold text-gold-ink" : "text-muted"
              }`}
            >
              <Icon name={n.icon} />
              <span className="truncate">{n.label.split(" ")[0]}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
