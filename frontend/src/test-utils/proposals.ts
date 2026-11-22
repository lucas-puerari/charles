import type { ProposalOut, RunOut } from "@/lib/api";

/** A decision an agent left on a GitLab thread: two options, the second recommended. */
export const proposal = (over: Partial<ProposalOut> = {}): ProposalOut => ({
  id: 5,
  kind: "gitlab",
  source_name: "GitLab",
  brand: "gitlab",
  ref: "g/app!60",
  project: "g/app",
  url: "https://gl/g/app/-/merge_requests/60#note_1",
  title: "Rollout of the new shape",
  reason: "Old and new signals refuse each other",
  options: [
    { label: "Hard cutover", detail: null },
    { label: "Alias for one release", detail: "Both names work until 2.0" },
  ],
  recommended: 2,
  source: "gitlab",
  item_kind: "changes_requested",
  status: "open",
  messages: [],
  run: null,
  created_at: "2026-11-17T08:00:00Z",
  updated_at: "2026-11-17T08:00:00Z",
  ...over,
});

/** A session Charles started (on an item or an answer). */
export const run = (over: Partial<RunOut> = {}): RunOut => ({
  id: 9,
  cli: "claude",
  status: "running",
  session_id: 4,
  agent_id: null,
  prompt_id: null,
  prompt_version: null,
  created_at: "2026-11-17T09:00:00Z",
  finished_at: null,
  result: null,
  ...over,
});
