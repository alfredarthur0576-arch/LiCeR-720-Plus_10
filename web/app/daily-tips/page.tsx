"use client";

import DailyTips from "@/components/DailyTips";

/**
 * DAILY TIPS - the 10, 20 and 2000-odds slips, on a page of their own.
 *
 * These were on the Dashboard, which was the wrong home for them: the 2000-odds
 * slip is 45 matches long, so the standings and the honesty note about what the
 * numbers mean ended up a full screen below the fold. The Dashboard is for
 * "what is on today"; this is for "what would a slip pay".
 */
export default function DailyTipsPage() {
  return (
    <div className="space-y-4">
      <section className="card p-4">
        <h1 className="text-lg font-semibold text-lead">Daily Tips</h1>
        <p className="mt-1 text-sm text-muted">
          Three separate slips, each built to its own total price and its own
          number of matches, spread across competitions with never two
          selections from the same match. Every slip shows the model&apos;s own
          estimate of how often it lands.
        </p>
      </section>

      <DailyTips />
    </div>
  );
}