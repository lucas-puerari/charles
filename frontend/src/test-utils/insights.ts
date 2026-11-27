import type { InsightsOut, UsageRow } from "@/lib/api";

const usage = (key: string, over: Partial<UsageRow> = {}): UsageRow => ({
  key,
  sessions: 0,
  requests: 0,
  turns: 0,
  tokens_in: 0,
  tokens_out: 0,
  cache_read: 0,
  cache_write: 0,
  cost: 0,
  ...over,
});

/** A 7-day insights report ending 2026-11-27, with something in every section; ``over`` replaces whole keys. */
export function insights(over: Partial<InsightsOut> = {}): InsightsOut {
  return {
    days: 7,
    totals: usage("total", { sessions: 3, requests: 40, tokens_in: 1000, tokens_out: 2000, cache_read: 8000, cache_write: 1000, cost: 12.5 }),
    previous: usage("previous", { tokens_in: 1000, tokens_out: 2000, cost: 10 }),
    online: 1,
    daily: [{ ...usage("2026-11-27", { cost: 12.5 }), day: "2026-11-27" }],
    by_project: [usage("/work/charles", { cost: 10 }), usage("/work/nova", { cost: 2.5 })],
    by_cli: [usage("claude", { cost: 12.5 })],
    by_model: [usage("claude-opus-5-5", { cost: 12.5 })],
    top_sessions: [
      { id: 9, cli: "claude", title: "Review MR 42", project_dir: "/work/charles", turns: 3, requests: 20, cache_read: 6000, share: 0.75 },
    ],
    runs: {
      runs: 10,
      done: 8,
      failed: 1,
      active: 1,
      scheduled: 6,
      cost: 4,
      median_seconds: 90,
      median_wait_seconds: 2,
      daily: [{ day: "2026-11-26", done: 8, failed: 1 }],
      by_agent: [{ key: "Reviewer", runs: 10, failed: 1, cost: 4, median_seconds: 90 }],
      by_prompt: [{ prompt: "Review", version: 3, runs: 10, failed: 0 }],
      recent_failures: [{ id: 5, title: "Reviewer (scheduled)", agent: "Reviewer", finished_at: null, result: "command too long" }],
    },
    inbox: {
      arrived: 4,
      resolved: 3,
      open: 2,
      median_open_seconds: 7200,
      by_kind: [{ kind: "review_requested", arrived: 4, resolved: 3, open: 2 }],
    },
    decisions: { asked: 2, resolved: 2, open: 0, median_resolve_seconds: 1200 },
    ...over,
  };
}
