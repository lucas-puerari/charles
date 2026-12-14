import { ApiError, api, getJson } from "@/lib/api";
import { mockFetch, requestUrl } from "@/test-utils/fetch";

function response(status: number, body: unknown, ok = status < 400): Response {
  return {
    ok,
    status,
    statusText: "Status text",
    json: () => (body instanceof Error ? Promise.reject(body) : Promise.resolve(body)),
  } as Response;
}

describe("api", () => {
  it("returns JSON on success", async () => {
    const fetcher = vi.fn().mockResolvedValue(response(200, { total: 0, items: [] }));
    await expect(api.sessions({ online: true }, fetcher)).resolves.toEqual({ total: 0, items: [] });
    expect(fetcher.mock.calls[0]![0]).toBe("/api/sessions?limit=100&online=true");
    await api.sessions(undefined, fetcher);
    expect(fetcher.mock.calls[1]![0]).toBe("/api/sessions?limit=100");
  });

  it("raises ApiError with the stable code", async () => {
    const fetcher = vi.fn().mockResolvedValue(response(404, { detail: "Session not found", code: "NOT_FOUND" }));
    const err = await getJson("/api/x", fetcher).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe("NOT_FOUND");
    expect((err as ApiError).message).toBe("Session not found");
  });

  it("keeps status text for non-JSON or untyped errors", async () => {
    const bad = vi.fn().mockResolvedValue(response(500, new Error("not json")));
    await expect(getJson("/api/x", bad)).rejects.toMatchObject({ message: "Status text", status: 500 });
    const odd = vi.fn().mockResolvedValue(response(502, { detail: 3 }));
    await expect(getJson("/api/x", odd)).rejects.toMatchObject({ message: "Status text", code: undefined });
  });

  it("uses global fetch by default", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(response(200, { ok: true }));
    await expect(getJson("/api/health")).resolves.toEqual({ ok: true });
    await api.sessions();
    spy.mockRestore();
  });
});

describe("api work endpoints", () => {
  it("calls the right method and path", async () => {
    const seen: string[] = [];
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      seen.push(`${init?.method ?? "GET"} ${requestUrl(input)}`);
      return input === "/api/providers/gitlab/sync"
        ? ({ ok: true, status: 204, statusText: "", json: () => Promise.reject(new Error("empty")) } as Response)
        : response(200, {});
    });
    await api.inbox();
    await api.itemDone(1);
    await api.itemSnooze(1, new Date("2026-11-18T09:00:00Z"));
    await api.itemUnsnooze(1);
    await api.itemsSeen([1, 2]);
    await api.providers();
    await api.updateProvider("gitlab", { enabled: false });
    await api.checkProvider("gitlab");
    await expect(api.syncProvider("gitlab")).resolves.toBeUndefined();
    await api.notionSources();
    await api.notionPages("a b");
    await api.notionSource("ds1");
    await api.startRun({ title: "t", prompt: "p", project_dir: "/w", cli: "claude" });
    await api.runClis();
    await api.workspace();
    await api.setWorkspace(["/w"]);
    await api.browse("~/a b");
    expect(seen).toEqual([
      "GET /api/inbox",
      "POST /api/inbox/1/done",
      "POST /api/inbox/1/snooze",
      "POST /api/inbox/1/unsnooze",
      "POST /api/inbox/seen",
      "GET /api/providers",
      "PATCH /api/providers/gitlab",
      "POST /api/providers/gitlab/check",
      "POST /api/providers/gitlab/sync",
      "GET /api/providers/notion/sources",
      "GET /api/providers/notion/pages?q=a%20b",
      "GET /api/providers/notion/sources/ds1",
      "POST /api/runs",
      "GET /api/runs/clis",
      "GET /api/workspace",
      "PUT /api/workspace",
      "GET /api/workspace/browse?path=~%2Fa%20b",
    ]);
    spy.mockRestore();
  });
});

describe("api endpoints", () => {
  afterEach(() => vi.restoreAllMocks());

  it("sends each call with its method, path and body", async () => {
    const calls = mockFetch();
    const prompt = { name: "Fix", body: "Fix {{url}}", use_for: "checks_failed" };
    const agent = { name: "Fixer", cli: "claude", prompt_id: 1, model: null, effort: null, allowed_tools: [] };
    const schedule = {
      agent_id: 2,
      every_minutes: 30,
      daily_at: null,
      enabled: true,
      active_from: "07:00",
      active_to: "20:00",
      weekdays_only: true,
      change_command: "glab api mrs",
      max_run_minutes: 60,
    };
    await api.conversation(5);
    await api.conversation(5, 200, 50);
    await api.itemsSeen([3], false);
    await api.itemAction(1, "approve");
    await api.itemAction(1, "reply", { text: "Thanks" });
    await api.proposals();
    await api.answerProposal(4, { option: 1 });
    await api.dismissProposal(4);
    await api.dismissProposal(4, "Not needed");
    await api.profile();
    await api.setProfile({ name: "Lucas", language: "en" });
    await api.runCliStatus();
    await api.runEfforts();
    await api.runModels("claude code");
    await api.prompts();
    await api.createPrompt(prompt);
    await api.updatePrompt(6, prompt);
    await api.promptRevisions(6);
    await api.restorePrompt(6, 2);
    await api.deletePrompt(6);
    await api.agents();
    await api.createAgent(agent);
    await api.updateAgent(8, agent);
    await api.deleteAgent(8);
    await api.schedules();
    await api.createSchedule(schedule);
    await api.updateSchedule(9, schedule);
    await api.deleteSchedule(9);
    await api.runSchedule(9);
    await api.insights({ days: 7 });
    await api.trajectories({ from: "2026-10-01", to: "2026-10-03" });
    expect(calls).toEqual([
      { method: "GET", url: "/api/sessions/5/conversation?offset=0&limit=200", body: undefined },
      { method: "GET", url: "/api/sessions/5/conversation?offset=200&limit=50", body: undefined },
      { method: "POST", url: "/api/inbox/seen", body: { ids: [3], seen: false } },
      { method: "POST", url: "/api/inbox/1/actions/approve", body: {} },
      { method: "POST", url: "/api/inbox/1/actions/reply", body: { text: "Thanks" } },
      { method: "GET", url: "/api/proposals", body: undefined },
      { method: "POST", url: "/api/proposals/4/answer", body: { option: 1 } },
      { method: "POST", url: "/api/proposals/4/resolve", body: { by: "user" } },
      { method: "POST", url: "/api/proposals/4/resolve", body: { by: "user", summary: "Not needed" } },
      { method: "GET", url: "/api/profile", body: undefined },
      { method: "PUT", url: "/api/profile", body: { name: "Lucas", language: "en" } },
      { method: "GET", url: "/api/runs/cli-status", body: undefined },
      { method: "GET", url: "/api/runs/efforts", body: undefined },
      { method: "GET", url: "/api/runs/models?cli=claude%20code", body: undefined },
      { method: "GET", url: "/api/prompts", body: undefined },
      { method: "POST", url: "/api/prompts", body: prompt },
      { method: "PUT", url: "/api/prompts/6", body: prompt },
      { method: "GET", url: "/api/prompts/6/revisions", body: undefined },
      { method: "POST", url: "/api/prompts/6/revisions/2/restore", body: undefined },
      { method: "DELETE", url: "/api/prompts/6", body: undefined },
      { method: "GET", url: "/api/agents", body: undefined },
      { method: "POST", url: "/api/agents", body: agent },
      { method: "PUT", url: "/api/agents/8", body: agent },
      { method: "DELETE", url: "/api/agents/8", body: undefined },
      { method: "GET", url: "/api/schedules", body: undefined },
      { method: "POST", url: "/api/schedules", body: schedule },
      { method: "PUT", url: "/api/schedules/9", body: schedule },
      { method: "DELETE", url: "/api/schedules/9", body: undefined },
      { method: "POST", url: "/api/schedules/9/run", body: undefined },
      { method: "GET", url: "/api/insights?days=7", body: undefined },
      { method: "GET", url: "/api/insights/trajectories?from=2026-10-01&to=2026-10-03", body: undefined },
    ]);
  });
});

describe("dev session", () => {
  it("retries a failed cookie bootstrap after the backend becomes available", async () => {
    vi.stubEnv("NODE_ENV", "development");
    let attempts = 0;
    const fetcher = vi.fn(async (input: RequestInfo | URL) => {
      if (requestUrl(input) === "/charles-session") return response(++attempts === 1 ? 404 : 200, {});
      return response(attempts < 2 ? 401 : 200, { ok: true });
    }) as unknown as typeof fetch;
    await expect(getJson("/api/inbox", fetcher)).rejects.toThrow("Could not establish the local session (404)");
    await expect(getJson("/api/inbox", fetcher)).resolves.toEqual({ ok: true });
    expect(attempts).toBe(2);
    vi.unstubAllEnvs();
  });

  it("gets the platform cookie once on 401 in development, then retries", async () => {
    vi.stubEnv("NODE_ENV", "development");
    const urls: string[] = [];
    let first = true;
    const fetcher = vi.fn(async (input: RequestInfo | URL) => {
      urls.push(requestUrl(input));
      if (requestUrl(input) === "/charles-session") return response(200, {});
      if (first) {
        first = false;
        return response(401, { detail: "Missing or invalid local token" });
      }
      return response(200, { ok: true });
    }) as unknown as typeof fetch;
    await expect(getJson("/api/inbox", fetcher)).resolves.toEqual({ ok: true });
    expect(urls).toEqual(["/api/inbox", "/charles-session", "/api/inbox"]);
    vi.unstubAllEnvs();
  });
});
