import { vi } from "vitest";

import type { AgentOut, PromptOut, ScheduleOut } from "@/lib/api";
import { requestBody, requestUrl } from "./fetch";

const MODELS = [
  { id: "opus", label: "Opus (latest)", provider: "Aliases" },
  {
    id: "anthropic/claude-haiku-5-5",
    label: "claude-haiku-5-5",
    provider: "anthropic",
  },
];
const EFFORTS = [
  { cli: "claude", levels: ["low", "high", "max"], custom: false },
  { cli: "pi", levels: ["off", "high"], custom: false },
  { cli: "opencode", levels: ["high"], custom: true },
];
const WORKSPACE = {
  folders: ["/w"],
  repos: [{ path: "/w/v2", name: "v2", remote: "o/v2", worktree: false }],
};
const PROMPT: PromptOut = {
  id: 5,
  use_for: null,
  name: "Deps",
  body: "Check deps",
  used_by: ["Nightly"], included_by: [],
  version: 1,
  created_at: "",
  updated_at: "",
};
export const AGENT: AgentOut = {
  id: 3,
  name: "Nightly",
  cli: "claude",
  prompt_id: 5,
  prompt_name: "Deps",
  model: null,
  effort: null,
  allowed_tools: ["Bash(git:*)"],
  created_at: "",
  updated_at: "",
};
export const SCHEDULE: ScheduleOut = {
  id: 8,
  agent_id: 3,
  agent_name: "Nightly",
  every_minutes: null,
  daily_at: "02:00",
  enabled: true,
  active_from: null,
  active_to: null,
  weekdays_only: false,
  change_command: null,
  max_run_minutes: null,
  next_run_at: "2026-11-17T12:00:00Z",
  fired_at: null,
  skipped_at: null,
  created_at: "",
  updated_at: "",
  last_run: null,
  runs: 0,
  failed_runs: 0,
};

interface Sent { method: string; url: string; body: unknown }

export function mockAgentsApi({
  status = 201,
  agents = [AGENT],
  prompts = [PROMPT],
}: { status?: number; agents?: AgentOut[]; prompts?: PromptOut[] } = {}) {
  const sent: Sent[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = requestUrl(input);
    if (init?.method && init.method !== "GET")
      sent.push({
        method: init.method,
        url,
        body: requestBody(init) ?? null,
      });
    if (url === "/api/workspace")
      return new Response(JSON.stringify(WORKSPACE), { status: 200 });
    if (url === "/api/runs/clis")
      return new Response(JSON.stringify(["claude", "pi"]), { status: 200 });
    if (url.startsWith("/api/runs/models"))
      return new Response(JSON.stringify(MODELS), { status: 200 });
    if (url === "/api/runs/efforts")
      return new Response(JSON.stringify(EFFORTS), { status: 200 });
    if (url === "/api/agents" && (init?.method ?? "GET") === "GET")
      return new Response(JSON.stringify(agents), { status: 200 });
    if (url === "/api/prompts" && (init?.method ?? "GET") === "GET")
      return new Response(JSON.stringify(prompts), { status: 200 });
    if (status >= 400)
      return new Response(JSON.stringify({ detail: "Already exists" }), {
        status,
      });
    return status === 204
      ? new Response(null, { status })
      : new Response(JSON.stringify({ id: 1 }), { status });
  });
  return sent;
}
