import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";

import AppShell from "@/components/AppShell";
import { ManifestProvider } from "@/components/Manifest";
import MusicProvider from "@/components/MusicProvider";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-sans",
});

export const metadata: Metadata = {
  title: "LiCeR-720+",
  description: "Football analysis and record-keeping. Predictions are estimates, not guarantees.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#faf7f0" },
    { media: "(prefers-color-scheme: dark)", color: "#0b0a08" },
  ],
  width: "device-width",
  initialScale: 1,
};

/**
 * The dark class is set on <html> before paint so there is no white flash on a
 * reload, and a small inline script restores the stored choice. Tailwind's
 * `dark:` variants and the CSS variables in globals.css both key off `.dark`.
 */
const THEME_BOOT = `
try {
  var d = localStorage.getItem('licer-theme');
  if (d === 'dark' || (!d && matchMedia('(prefers-color-scheme: dark)').matches))
    document.documentElement.classList.add('dark');
} catch (e) {}
`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={inter.variable}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
      </head>
      <body className="font-sans antialiased">
        <ManifestProvider>
          {/* Above AppShell on purpose: the audio element must survive a route
              change, or every nav click would restart the track. */}
          <MusicProvider>
            <AppShell>{children}</AppShell>
          </MusicProvider>
        </ManifestProvider>
      </body>
    </html>
  );
}
