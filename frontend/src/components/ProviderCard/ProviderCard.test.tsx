import {
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

import type { ProviderOut } from "@/lib/api";

import { ProviderCard, workspaceOf, workspaceSummary } from "@/components/ProviderCard";
import { wrap } from "@/test-utils/render";
import { requestBody, requestUrl } from "@/test-utils/fetch";

const provider = (over: Partial<ProviderOut> = {}): ProviderOut => ({
  kind: "gitlab",
  name: "GitLab",
  category: "code_host",
  cli: "glab",
  description: "Merge requests and issues.",
  install_hint: "brew install glab",
  login_hint: "glab auth login",
  cli_status: {
    installed: true,
    path: "/opt/homebrew/bin/glab",
    version: "glab 1.50",
    authenticated: true,
    account: "lucas",
    error: null,
    hosts: [],
    checked_at: null,
  },
  config: {},
  config_problem: null,
  enabled: false,
  active: false,
  poll_seconds: 300,
  last_sync_at: null,
  last_error: null,
  open_items: 0,
  rate_limit: "1000/h",
  rate_used: 12,
  rate_env: "CHARLES_RATE_LIMIT_GITLAB",
  brand: (over.kind ?? "gitlab").startsWith("notion") ? "notion" : (over.kind ?? "gitlab"),
  // The backend names the workspace from the provider's settings (see ``Provider.workspace``).
  workspace: [over.config?.host, over.config?.source_title, over.config?.root_page_title].find((v): v is string => typeof v === "string") ?? null,
  ...over,
});

type Handler = (url: string, init?: RequestInit) => unknown;

function mockFetch(handler: Handler) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = requestUrl(input);
    calls.push({
      url,
      method: init?.method ?? "GET",
      body: requestBody(init) ?? undefined,
    });
    const out = handler(url, init);
    return out instanceof Response
      ? out
      : new Response(JSON.stringify(out ?? {}), { status: 200 });
  });
  return calls;
}

function renderCard(p: ProviderOut) {
  return wrap(<ProviderCard p={p} />);
}

describe("ProviderCard", () => {
  afterEach(() => vi.restoreAllMocks());

  it("can be turned on when the CLI is installed and logged in", async () => {
    const calls = mockFetch(() => provider({ enabled: true, active: true }));
    renderCard(provider());
    expect(screen.getByText(/CLI installed \(glab 1.50\)/)).toBeInTheDocument();
    expect(screen.getByText("Logged in as lucas")).toBeInTheDocument();
    expect(screen.getByText("GitLab")).toBeInTheDocument();
    expect(screen.getByText(/12 of 1000\/h calls used/)).toBeInTheDocument();
    // The variable that sets the limit shows on hover; the bar shows how much is used.
    expect(screen.getByLabelText("Rate limit, set with CHARLES_RATE_LIMIT_GITLAB")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Calls used" })).toHaveAttribute("aria-valuenow", "1.2");
    fireEvent.click(screen.getByRole("switch", { name: "Activate Code · GitLab" }));
    await waitFor(() =>
      expect(calls[0]).toMatchObject({
        url: "/api/providers/gitlab",
        method: "PATCH",
        body: { enabled: true },
      }),
    );
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Check every" }));
    fireEvent.click(await screen.findByRole("option", { name: "10 min" }));
    await waitFor(() =>
      expect(
        calls.some(
          (c) =>
            c.method === "PATCH" &&
            (c.body as { poll_seconds?: number }).poll_seconds === 600,
        ),
      ).toBe(true),
    );
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url === "/api/providers/gitlab/check")).toBe(
        true,
      ),
    );
  });

  it("explains what is missing and stays off", () => {
    renderCard(
      provider({
        cli_status: {
          ...provider().cli_status,
          installed: false,
          authenticated: false,
          version: null,
          error: "glab is not installed",
        },
      }),
    );
    expect(screen.getByText("brew install glab")).toBeInTheDocument();
    expect(screen.getByText("glab auth login")).toBeInTheDocument();
    expect(
      screen.getByRole("switch", { name: "Activate Code · GitLab" }),
    ).toBeDisabled();
  });

  it("shows login errors and non-brew install hints", () => {
    renderCard(
      provider({
        kind: "notion_tasks",
        category: "tasks",
        name: "Notion",
        cli: "ntn",
        install_hint: "Install ntn, the Notion CLI",
        login_hint: "ntn login",
        cli_status: {
          ...provider().cli_status,
          installed: false,
          authenticated: false,
          error: "x",
        },
        config_problem: "Choose the task database and the statuses to follow",
      }),
    );
    expect(screen.getByText(/Install ntn, the Notion CLI/)).toBeInTheDocument();
    expect(screen.getByText(/Choose the task database/)).toBeInTheDocument();
    const st = provider().cli_status;
    renderCard(
      provider({
        cli_status: { ...st, authenticated: false, error: "HTTP 401" },
      }),
    );
    expect(screen.getByText("HTTP 401")).toBeInTheDocument();
  });

  it("active card syncs and shows errors", async () => {
    const calls = mockFetch((url) =>
      url.endsWith("/sync")
        ? new Response(JSON.stringify({ detail: "glab: timeout" }), {
            status: 502,
          })
        : {},
    );
    renderCard(
      provider({
        enabled: true,
        active: true,
        open_items: 3,
        last_error: "rate limited",
        last_sync_at: null,
        rate_limit: null,
      }),
    );
    expect(screen.getByText("No rate limit")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar", { name: "Calls used" })).toBeNull();
    expect(screen.getByText("3 open items · not synced yet")).toBeInTheDocument();
    expect(
      screen.getByRole("combobox", { name: "Check every" }),
    ).toHaveTextContent("5 min");
    expect(screen.getByText(/3 open/)).toBeInTheDocument();
    expect(screen.getByText("rate limited")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Sync now" }));
    expect(await screen.findByText("glab: timeout")).toBeInTheDocument();
    expect(calls[0]!.url).toBe("/api/providers/gitlab/sync");
  });

  it("lets you pick the GitLab host", async () => {
    const calls = mockFetch(() => ({}));
    const st = provider().cli_status;
    renderCard(
      provider({
        kind: "gitlab",
        name: "GitLab",
        cli: "glab",
        cli_status: { ...st, hosts: ["a.example", "b.example"] },
      }),
    );
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "GitLab host" }));
    fireEvent.click(await screen.findByRole("option", { name: "b.example" }));
    await waitFor(() =>
      expect(calls[0]!.body).toEqual({ config: { host: "b.example" } }),
    );
  });

  it("sets the dependency bots of a code host, GitHub included", async () => {
    const calls = mockFetch((_url, init) => (init?.method === "PATCH" ? provider() : {}));
    const st = provider().cli_status;
    renderCard(
      provider({
        kind: "github",
        name: "GitHub",
        cli: "gh",
        config: { bot_authors: ["renovate", "ci-bot"] },
        cli_status: { ...st, hosts: ["github.com"] },
      }),
    );
    expect(screen.getByRole("img", { name: "GitHub" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "GitHub host" })).toHaveTextContent("github.com");
    const bots = screen.getByRole("textbox", { name: "Dependency bots" });
    expect(bots).toHaveValue("renovate, ci-bot");
    fireEvent.blur(bots); // unchanged: nothing saved
    fireEvent.change(bots, { target: { value: " renovate " } });
    fireEvent.blur(bots);
    await waitFor(() => expect(calls.map((c) => c.body)).toEqual([{ config: { bot_authors: "renovate" } }]));
  });

  it("turns the dependency updates autopilot on for GitLab only", async () => {
    const calls = mockFetch((_url, init) => (init?.method === "PATCH" ? provider() : {}));
    const st = provider().cli_status;
    const gitlab = provider({ kind: "gitlab", name: "GitLab", cli: "glab", cli_status: { ...st, hosts: ["gl.example"] } });
    const { unmount } = renderCard(gitlab);
    const autopilot = screen.getByRole("switch", { name: "Rebase and merge dependency updates on their own" });
    expect(autopilot).not.toBeChecked();
    fireEvent.click(autopilot);
    await waitFor(() => expect(calls.map((c) => c.body)).toEqual([{ config: { auto_merge_bots: true } }]));
    unmount();
    renderCard({ ...gitlab, config: { auto_merge_bots: true } });
    expect(screen.getByRole("switch", { name: "Rebase and merge dependency updates on their own" })).toBeChecked();
  });

  it("offers no autopilot where Charles cannot run it", () => {
    mockFetch(() => ({}));
    renderCard(provider({ kind: "github", name: "GitHub", cli: "gh" }));
    expect(screen.queryByRole("switch", { name: /dependency updates on their own/ })).toBeNull();
  });

  it("reads dependency bots saved as one line", () => {
    mockFetch(() => ({}));
    renderCard(provider({ config: { bot_authors: "renovate, dependabot" } }));
    expect(screen.getByRole("textbox", { name: "Dependency bots" })).toHaveValue("renovate, dependabot");
  });

  it("configures Notion from pickers", async () => {
    const calls = mockFetch((url, init) => {
      if (url === "/api/providers/notion/sources")
        return [
          { id: "ds1", title: "Tasks" },
          { id: "aaaa1111-0000", title: "Untitled" },
          { id: "bbbb2222-0000", title: "Untitled" },
        ];
      if (url === "/api/providers/notion/sources/ds1")
        return [
          { name: "Status", type: "status", options: ["To do", "Doing"] },
          { name: "Stage", type: "select", options: ["A"] },
          { name: "Owner", type: "people", options: [] },
        ];
      return init?.method === "PATCH" ? {} : undefined;
    });
    const notion = provider({
      kind: "notion_tasks",
      name: "Notion",
      cli: "ntn",
      config: {
        source_id: "ds1",
        status_property: "Status",
        statuses: ["To do"],
      },
    });
    renderCard(notion);
    expect(await screen.findByDisplayValue("Tasks")).toBeInTheDocument();
    const errors = vi.spyOn(console, "error");
    fireEvent.mouseDown(
      screen.getByRole("combobox", { name: "Task database" }),
    );
    expect(
      await screen.findByRole("option", { name: /aaaa1111/ }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("option", { name: /bbbb2222/ }),
    ).toBeInTheDocument();
    expect(
      errors.mock.calls.some((c) => String(c[0]).includes("same key")),
    ).toBe(false);
    fireEvent.keyDown(screen.getByRole("combobox", { name: "Task database" }), {
      key: "Escape",
    });
    const patches = () =>
      calls.filter((c) => c.method === "PATCH").map((c) => c.body);

    fireEvent.mouseDown(
      await screen.findByRole("combobox", { name: "Status property" }),
    );
    fireEvent.click(await screen.findByRole("option", { name: "Stage" }));
    await waitFor(() =>
      expect(patches()).toContainEqual({
        config: {
          status_property: "Stage",
          status_type: "select",
          statuses: [],
        },
      }),
    );

    const statuses = screen.getByRole("combobox", {
      name: "Statuses that need attention",
    });
    fireEvent.mouseDown(statuses);
    fireEvent.click(await screen.findByRole("option", { name: "Doing" }));
    await waitFor(() =>
      expect(patches()).toContainEqual({
        config: {
          status_property: "Status",
          status_type: "status",
          statuses: ["To do", "Doing"],
        },
      }),
    );

    fireEvent.mouseDown(
      screen.getByRole("combobox", { name: /Assigned to me via/ }),
    );
    fireEvent.click(await screen.findByRole("option", { name: "Owner" }));
    await waitFor(() =>
      expect(patches()).toContainEqual({
        config: { assignee_property: "Owner" },
      }),
    );

    const db = screen.getByRole("combobox", { name: "Task database" });
    fireEvent.mouseDown(db);
    const listbox = await screen.findByRole("listbox");
    fireEvent.click(within(listbox).getByText("Tasks"));
    fireEvent.change(db, { target: { value: "" } });
    fireEvent.keyDown(db, { key: "Escape" });
  });
});

describe("Notion Docs card", () => {
  afterEach(() => vi.restoreAllMocks());

  it("needs a root page and picks it by search", async () => {
    const calls = mockFetch((url, init) => {
      if (url.startsWith("/api/providers/notion/pages"))
        return [{ id: "p1", title: "Engineering", url: "https://n/p1" }];
      return init?.method === "PATCH" ? {} : undefined;
    });
    renderCard(
      provider({
        kind: "notion_docs",
        category: "docs",
        name: "Notion",
        cli: "ntn",
        config_problem: "Choose the root page of the documentation",
      }),
    );
    expect(screen.getByRole("img", { name: "Notion" })).toBeInTheDocument();
    expect(
      screen.getByText("Choose the root page of the documentation"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("switch", { name: "Activate Documentation · Notion" }),
    ).toBeDisabled();
    const box = screen.getByRole("combobox", {
      name: "Documentation root page",
    });
    fireEvent.change(box, { target: { value: "eng" } });
    fireEvent.click(await screen.findByRole("option", { name: /Engineering/ }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
        config: {
          root_page_id: "p1",
          root_page_title: "Engineering",
          root_page_url: "https://n/p1",
        },
      }),
    );
    expect(
      calls.some((c) => c.url === "/api/providers/notion/pages?q=eng"),
    ).toBe(true);
  });

  it("shows the chosen root page and syncs comment threads when active", () => {
    mockFetch(() => []);
    renderCard(
      provider({
        kind: "notion_docs",
        category: "docs",
        name: "Notion",
        enabled: true,
        active: true,
        config: {
          root_page_id: "p1",
          root_page_title: "Engineering",
          root_page_url: "https://n/p1",
        },
      }),
    );
    expect(screen.getByText("Workspace: Engineering")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Sync now" }),
    ).toBeInTheDocument();
    // Set once, the workspace fields fold behind what they are set to.
    expect(screen.getByText("Engineering")).toBeInTheDocument();
    expect(screen.queryByDisplayValue("Engineering")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Change" }));
    expect(screen.getByDisplayValue("Engineering")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.queryByDisplayValue("Engineering")).toBeNull();
  });
});

describe("workspaceSummary", () => {
  it("says in one line what the folded workspace fields are set to", () => {
    expect(workspaceSummary(provider({ config: { host: "gitlab.example.com" } }))).toBe("gitlab.example.com · bots: Renovate, Dependabot");
    expect(
      workspaceSummary(provider({ config: { host: "gitlab.example.com", bot_authors: ["renovate"], auto_merge_bots: true } })),
    ).toBe("gitlab.example.com · bots: renovate · updates merge on their own");
    expect(workspaceSummary(provider({ config: { host: "h", bot_authors: "bot-a, bot-b" } }))).toBe("h · bots: bot-a, bot-b");
    const tasks = { kind: "notion_tasks", category: "tasks", name: "Notion" };
    expect(workspaceSummary(provider({ ...tasks, config: { source_title: "Tasks", statuses: ["Todo", "Doing"] } }))).toBe(
      "Tasks · 2 statuses followed",
    );
    expect(workspaceSummary(provider({ ...tasks, config: { source_title: "Tasks", statuses: ["Todo"] } }))).toBe(
      "Tasks · 1 status followed",
    );
    expect(workspaceSummary(provider({ ...tasks, config: { source_title: "Tasks" } }))).toBe("Tasks");
  });
});

describe("Footer", () => {
  afterEach(() => vi.restoreAllMocks());

  it("names what is open and when it last synced, and shows a nearly used budget in orange", () => {
    mockFetch(() => ({}));
    const at = new Date(Date.now() - 5 * 60_000).toISOString();
    renderCard(provider({ kind: "notion_docs", category: "docs", name: "Notion", enabled: true, active: true, open_items: 2, last_sync_at: at, rate_limit: "100/m", rate_used: 90 }));
    expect(screen.getByText("2 open threads · synced 5m ago")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Calls used" })).toHaveClass("MuiLinearProgress-colorWarning");
  });

  it("counts tasks for a task provider, and items for any category it does not know", () => {
    mockFetch(() => ({}));
    const { unmount } = renderCard(provider({ kind: "notion_tasks", category: "tasks", name: "Notion", enabled: true, active: true, open_items: 4 }));
    expect(screen.getByText(/^4 open tasks/)).toBeInTheDocument();
    unmount();
    renderCard(provider({ category: "chat", enabled: true, active: true, open_items: 1 }));
    expect(screen.getByText(/^1 open item ·/)).toBeInTheDocument();
  });

  it("says Off for a provider switched off, whether or not it could be turned on", () => {
    mockFetch(() => ({}));
    renderCard(provider({ enabled: false }));
    expect(screen.getByText("Off")).toBeInTheDocument();
    expect(screen.queryByText("Ready")).toBeNull();
  });
});

describe("Check every", () => {
  afterEach(() => vi.restoreAllMocks());

  it("keeps an unusual interval selectable", () => {
    mockFetch(() => ({}));
    renderCard(provider({ poll_seconds: 45 }));
    expect(
      screen.getByRole("combobox", { name: "Check every" }),
    ).toHaveTextContent("45 s");
  });
});

describe("Pending checks", () => {
  afterEach(() => vi.restoreAllMocks());

  /** Holds every request until `release` is called; then answers with `answer`. */
  function holdFetch(answer: ProviderOut) {
    let release = () => {};
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => {
      await held;
      return new Response(JSON.stringify(answer), { status: 200 });
    });
    return () => release();
  }

  it("spins on Sync now while it syncs, then says it is done", async () => {
    const active = provider({ enabled: true, active: true });
    const release = holdFetch(active);
    renderCard(active);
    fireEvent.click(screen.getByRole("button", { name: "Sync now" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Sync now" })).toBeDisabled());
    expect(within(screen.getByRole("button", { name: "Sync now" })).getByRole("progressbar")).toBeInTheDocument();
    release();
    await waitFor(() => expect(screen.getByRole("button", { name: "Sync now" })).toBeEnabled());
    expect(await screen.findByText(`${active.name} synced`)).toBeInTheDocument();
  });

  it("does not say a sync worked when it failed: the card shows why", async () => {
    const failed = provider({ enabled: true, active: true, last_error: "glab: 401" });
    const release = holdFetch(failed);
    renderCard(provider({ enabled: true, active: true }));
    fireEvent.click(screen.getByRole("button", { name: "Sync now" }));
    release();
    await waitFor(() => expect(screen.getByRole("button", { name: "Sync now" })).toBeEnabled());
    expect(screen.queryByRole("alert", { name: /synced/ })).toBeNull();
    expect(screen.queryByText(/ synced$/)).toBeNull();
  });

  it("spins on Check again while it checks, then says it is done unless the CLI still fails", async () => {
    const release = holdFetch(provider());
    renderCard(provider());
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Check again" })).toBeDisabled());
    release();
    await waitFor(() => expect(screen.getByRole("button", { name: "Check again" })).toBeEnabled());
    expect(await screen.findByText(`${provider().name} checked`)).toBeInTheDocument();
  });

  it("does not say a check worked when the CLI still fails", async () => {
    const broken = provider();
    const release = holdFetch({ ...broken, cli_status: { ...broken.cli_status, error: "not logged in" } });
    renderCard(broken);
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    release();
    await waitFor(() => expect(screen.getByRole("button", { name: "Check again" })).toBeEnabled());
    expect(screen.queryByText(/ checked$/)).toBeNull();
  });
});

describe("Other providers", () => {
  it("shows the CLI without a version and asks for a workspace it cannot name", () => {
    const st = provider().cli_status;
    const other = provider({ kind: "jira", name: "Jira", cli: "jira", cli_status: { ...st, version: null } });
    expect(workspaceOf(other)).toBeNull();
    renderCard(other);
    expect(screen.getByText("CLI installed")).toBeInTheDocument();
    expect(screen.getByText("Choose the workspace")).toBeInTheDocument();
  });
});
