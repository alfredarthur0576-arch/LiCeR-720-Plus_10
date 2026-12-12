import type { Config } from "tailwindcss";

/**
 * The theme palette lives in app/globals.css as `--token: r g b` triplets, and
 * these entries are the only place JavaScript needs to know about colour. Using
 * the `rgb(var(--x) / <alpha-value>)` form (rather than a raw hex) is what lets
 * Tailwind's opacity modifiers work - `bg-panel-2/60` compiles to a real rgba()
 * and stays correct when the theme flips, instead of failing because a colour
 * was defined as a bare var().
 *
 * Keep these in step with the two blocks in globals.css: that file owns the
 * values, this file owns the names.
 */
const t = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: t("bg"),
        panel: t("panel"),
        "panel-2": t("panel-2"),
        border: t("border"),
        "border-strong": t("border-strong"),
        text: t("text"),
        muted: t("muted"),
        faint: t("faint"),
        gold: t("gold"),
        "gold-ink": t("gold-ink"),
        "gold-soft": t("gold-soft"),
        green: t("green"),
        "green-ink": t("green-ink"),
        "green-soft": t("green-soft"),
        red: t("red"),
        "red-ink": t("red-ink"),
        "red-soft": t("red-soft"),
        sidebar: t("sidebar"),
        "sidebar-text": t("sidebar-text"),
        "sidebar-hover": t("sidebar-hover"),
        "sidebar-active": t("sidebar-active"),
        "on-gold": t("on-gold"),
      },
      borderRadius: { xl2: "1.25rem" },
      fontFamily: {
        sans: ["var(--font-sans)", "Segoe UI", "system-ui", "sans-serif"],
        mono: ["Cascadia Mono", "Consolas", "monospace"],
      },
      fontSize: {
        micro: ["0.6875rem", { lineHeight: "1rem" }],
        sm: ["0.8125rem", { lineHeight: "1.25rem" }],
        base: ["0.875rem", { lineHeight: "1.4rem" }],
        lead: ["0.9375rem", { lineHeight: "1.5rem" }],
        title: ["1.1875rem", { lineHeight: "1.6rem" }],
        display: ["1.6875rem", { lineHeight: "2rem" }],
      },
      boxShadow: {
        card: "0 1px 2px rgb(0 0 0 / 0.04), 0 8px 24px -12px rgb(0 0 0 / 0.12)",
      },
    },
  },
  plugins: [],
};

export default config;
