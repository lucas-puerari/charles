import type { InsightsOut, TrajectoriesOut, UsageRow } from "@/lib/api";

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
    start: "2026-11-21",
    end: "2026-11-27",
    days: 7,
    totals: usage("total", { sessions: 3, requests: 40, tokens_in: 1000, tokens_out: 2000, cache_read: 8000, cache_write: 1000, cost: 12.5 }),
    previous: usage("previous", { tokens_in: 1000, tokens_out: 2000, cost: 10 }),
    online: 1,
    daily: [{ ...usage("2026-11-27", { cost: 12.5 }), day: "2026-11-27" }],
    by_project: [usage("/work/charles", { cost: 10 }), usage("/work/nova", { cost: 2.5 })],
    by_cli: [usage("claude", { cost: 12.5 })],
    by_model: [usage("claude-opus-5-5", { cost: 12.5 })],
    top_sessions: [
      { id: 9, cli: "claude", title: "Review MR 42", project_dir: "/work/charles", turns: 3, requests: 20, cache_read: 6000, share: 0.75, seconds: 5100 },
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
      recent_failures: [{ id: 5, title: "Reviewer (scheduled)", agent: "Reviewer", finished_at: null, result: "command too long", seconds: 45 }],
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

/** Trajectories of two finished runs, one of them with a failure that came back; ``over`` replaces whole keys. */
export function trajectories(over: Partial<TrajectoriesOut> = {}): TrajectoriesOut {
  const failed = { category: "provider", failed: true, signature: "glab api: exit N" } as const;
  return {
    runs: 2,
    unreadable: 1,
    by_agent: [
      { agent: "Reviewer", runs: 1, median_steps: 4, steps: 4, failed_steps: 2, repeated_failures: 1, handed_back: 1, fix_loops: 0 },
      { agent: "No agent", runs: 1, median_steps: 2, steps: 2, failed_steps: 0, repeated_failures: 0, handed_back: 0, fix_loops: 0 },
    ],
    signatures: [{ signature: "glab api: exit N", count: 2, runs: 1, agents: ["Reviewer"], last_run_id: 5 }],
    recent: [
      {
        id: 6,
        title: "Ad hoc run",
        agent: null,
        status: "done",
        finished_at: null,
        seconds: 600,
        session_id: 12,
        total: 2,
        steps: [
          { category: "prompt", failed: false, signature: null },
          { category: "test", failed: false, signature: null },
        ],
      },
      {
        id: 5,
        title: "Review MR 7",
        agent: "Reviewer",
        status: "failed",
        finished_at: null,
        seconds: null,
        session_id: 11,
        total: 5,
        steps: [{ category: "read", failed: false, signature: null }, failed, failed, { category: "prompt", failed: false, signature: null }],
      },
    ],
    ...over,
  };
}
