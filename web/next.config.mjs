/**
 * The browser only ever talks to Next (same origin). Next forwards /api and
 * /crest to the Python server, which means:
 *   - no CORS to configure,
 *   - the session cookie is set on one origin, so it is never exposed to a
 *     third-party page,
 *   - the Python server can stay bound to 127.0.0.1 and never be reached
 *     directly by the browser.
 */
const API = process.env.LICER_API || "http://127.0.0.1:8720";

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Next 16 blocks its dev resources (including the HMR client) for origins it
  // does not recognise. Without this, loading the site via 127.0.0.1 leaves the
  // page server-rendered but never hydrated: no React effects run, so every
  // fetch silently never happens and the UI looks empty. Both hostnames are
  // listed because people type either one.
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${API}/api/:path*` },
      { source: "/crest/:path*", destination: `${API}/crest/:path*` },
      // The crest and league-logo images, and the manifest that says which of
      // them exist. These three have to be listed here too: a rewrite only
      // happens for paths Next knows about, so a missing entry is a plain 404
      // rather than a proxy. With /manifest.json missing, the client had no
      // idea which crests existed and quietly drew initials badges for all of
      // them, and with /league/* missing every competition fell back to the
      // in-house roundel - which looked like missing artwork, not a bad proxy.
      { source: "/league/:path*", destination: `${API}/league/:path*` },
      { source: "/manifest.json", destination: `${API}/manifest.json` },
    ];
  },
  // The dev server proxies to a Python process that may restart; don't cache.
  // Same for the image paths: the engine rescans crests/ and leagues/ at
  // startup, so after a fetch run a cached 404 would hide a crest that is now
  // on disk.
  async headers() {
    const noStore = [{ key: "Cache-Control", value: "no-store" }];
    return [
      { source: "/api/:path*", headers: noStore },
      { source: "/crest/:path*", headers: noStore },
      { source: "/league/:path*", headers: noStore },
      { source: "/manifest.json", headers: noStore },
    ];
  },
};

export default nextConfig;
