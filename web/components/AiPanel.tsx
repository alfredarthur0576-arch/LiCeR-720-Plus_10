"use client";

import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "@/lib/api";
import type { AiItem, AiPayload } from "@/lib/types";

const MARK = "✦";

function Item({ text, tone }: { text: string; tone: "gold" | "red" | "faint" | "green" }) {
  const colour =
    tone === "gold" ? "text-gold-ink" : tone === "red" ? "text-red-ink" : tone === "green" ? "text-green-ink" : "text-faint";
  return (
    <li className="flex gap-2">
      <span className={`shrink-0 font-extrabold ${colour}`}>•</span>
      <span className="text-sm leading-relaxed">{text}</span>
    </li>
  );
}

function Block({ title, items, tone }: { title: string; items: AiItem[]; tone: "gold" | "red" | "faint" | "green" }) {
  if (!items.length) return null;
  return (
    <div>
      <p className="eyebrow mb-1.5">{title}</p>
      <ul className="space-y-1">
        {items.map((it, i) => (
          <Item key={i} text={it.text} tone={tone} />
        ))}
      </ul>
    </div>
  );
}

type State =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "error"; message: string }
  | { kind: "ready"; payload: AiPayload; cached: boolean };

/**
 * AI commentary. The same honesty rule as the desktop app: the probabilities on
 * the page come from the statistical model, and the AI only explains them.
 * Anything the model believes from memory is shown in its own clearly labelled
 * block, because that is the part most likely to be wrong.
 */
export default function AiPanel({
  div,
  home,
  away,
  matchDate,
  autoRun = true,
}: {
  div: string;
  home: string;
  away: string;
  matchDate?: string;
  autoRun?: boolean;
}) {
  const [state, setState] = useState<State>({ kind: "idle" });

  const key = `${div}|${home}|${away}|${matchDate || ""}`;

  const run = useCallback(
    async (force: boolean) => {
      if (!div || !home || !away || home === away) return;
      setState({ kind: "loading" });
      try {
        const r = await api.aiAnalyse(div, home, away, matchDate || "", force);
        setState({ kind: "ready", payload: r.payload, cached: r.cached });
      } catch (e) {
        setState({
          kind: "error",
          message: e instanceof ApiError ? e.message : "The AI request failed.",
        });
      }
    },
    [div, home, away, matchDate]
  );

  // Re-run whenever the match changes, but only if the feature is on, so a
  // locked-down or keyless setup does not fire a doomed request every click.
  useEffect(() => {
    if (!autoRun) return;
    if (!div || !home || !away || home === away) {
      setState({ kind: "idle" });
      return;
    }
    void run(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, autoRun]);

  if (state.kind === "idle") return null;

  if (state.kind === "loading") {
    return (
      <section className="card p-4">
        <Header />
        <p className="text-sm text-muted">
          Thinking about {home} v {away}...
        </p>
      </section>
    );
  }

  if (state.kind === "error") {
    return (
      <section className="card p-4">
        <Header />
        <p className="rounded-xl border border-red/40 bg-red-soft px-3 py-2 text-sm text-red-ink">
          {state.message}
        </p>
        <div className="mt-3 flex items-center gap-3">
          <button className="btn btn-primary" onClick={() => void run(true)}>
            Try again
          </button>
          <span className="text-micro text-faint">
            Cached answers still work, and nothing else here needs the internet.
          </span>
        </div>
      </section>
    );
  }

  const { payload: p, cached } = state;
  const unverified = (p.context || []).filter((c) => !c.verified);
  const verifiedCtx = (p.context || []).filter((c) => c.verified);

  return (
    <section className="card p-4">
      <Header
        right={
          <div className="flex items-center gap-2">
            {p.confidence && (
              <span className="badge border-gold bg-gold-soft text-gold-ink">
                confidence: {p.confidence}
              </span>
            )}
            {cached && (
              <span className="badge border-green bg-green-soft text-green-ink">
                cached - no request used
              </span>
            )}
          </div>
        }
      />

      <p className="text-sm leading-relaxed">{p.verdict}</p>

      <div className="mt-4 space-y-3">
        <Block title="What the numbers say" items={p.points || []} tone="gold" />
        <Block title="Risks to be aware of" items={p.risks || []} tone="red" />
        {unverified.length > 0 && (
          <Block
            title="Possible context - unverified, check before trusting"
            items={unverified}
            tone="faint"
          />
        )}
        {verifiedCtx.length > 0 && (
          <Block title="Context (from web search)" items={verifiedCtx} tone="green" />
        )}
      </div>

      <hr className="my-4 border-border" />

      <p className="text-micro leading-relaxed text-faint">
        AI commentary, not a prediction. The probabilities on this page come from the statistical
        model; the AI only explains them. It has no live data, so treat anything above as a second
        opinion to check, not fact.
      </p>
      {p.model && <p className="mt-1 text-micro text-faint">model: {p.model}</p>}
    </section>
  );
}

function Header({ right }: { right?: React.ReactNode }) {
  return (
    <header className="mb-3 flex items-center justify-between gap-3">
      <h2 className="flex items-center gap-2 text-lead font-semibold">
        <span className="text-gold">{MARK}</span> AI Insights
      </h2>
      {right}
    </header>
  );
}
