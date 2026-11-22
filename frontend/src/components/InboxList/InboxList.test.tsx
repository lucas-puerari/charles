import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import type { ItemOut, ProposalOut, RunOut } from "@/lib/api";
import { presented } from "@/test-utils/items";

import { InboxList } from "@/components/InboxList";
import { requestBody, requestUrl } from "@/test-utils/fetch";

const item = (over: Partial<ItemOut> = {}): ItemOut => presented({
  id: 1,
  source: "gitlab",
  kind: "review_requested",
  title: "Review me",
  url: "https://gl/g/app/-/merge_requests/1",
  project: "g/app",
  state: "open",
  snooze_until: null,
  payload: { ref: "g/app!1", author: "ana", updated_at: "2026-11-17T08:00:00Z" },
  first_seen_at: "2026-11-17T08:00:00Z",
  updated_at: "2026-11-17T08:00:00Z",
  run: null,
  actions: [],
  unread: false,
  ...over,
});

const RUN: RunOut = { id: 9, cli: "claude", status: "running", session_id: 1, agent_id: null, prompt_id: null, prompt_version: null, created_at: "2026-11-17T09:00:00Z", finished_at: null, result: null };

const ITEMS = () => [
  item({ id: 1, kind: "checks_failed", title: "Fix CI", payload: { ref: "g/app!1", ci: "failed", threads: 2, updated_at: "2026-11-17T07:00:00Z" } }),
  item({ id: 2, title: "Review me", actions: ["approve"], unread: true, payload: { ref: "g/app!2", author: "ana", ci: "success", threads: 0 } }),
  item({ id: 3, kind: "ready_to_merge", title: "Bump lodash", actions: ["merge"], payload: { ref: "g/app!3", bot: true } }),
  item({ id: 4, kind: "ready_to_merge", title: "Bump react", project: "g/web", actions: ["merge"], payload: { ref: "g/web!4", bot: true } }),
  item({ id: 5, source: "notion_docs", kind: "notion_comment", title: "Spec: why?", project: null, url: null, actions: ["reply"], payload: { page: "Spec", author: "carl" } }),
  item({ id: 6, kind: "changes_requested", title: "Delegated", payload: { ref: "g/app!6", author: "ana", updated_at: "2026-11-17T08:00:00Z" }, run: { ...RUN, result: "Fixed the tests\nall green" } }),
  item({ id: 7, source: "notion_tasks", kind: "notion_task", title: "Write docs", project: null, actions: ["set_status"], payload: { status: "In progress" } }),
];
const SNOOZED = () => [item({ id: 8, title: "Later", state: "snoozed", snooze_until: "2026-11-18T09:00:00Z" })];

interface Call { method: string; url: string; body: unknown }

function mockApi(failMergeId?: number) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = requestUrl(input);
    const method = init?.method ?? "GET";
    if (method !== "GET") calls.push({ method, url, body: requestBody(init) ?? null });
    if (failMergeId && url === `/api/inbox/${failMergeId}/actions/merge`) {
      return new Response(JSON.stringify({ detail: "pipeline not green" }), { status: 502 });
    }
    if (url === "/api/inbox/seen") return new Response(null, { status: 204 });
    return new Response(url === "/api/providers" ? "[]" : "{}", { status: 200 });
  });
  return calls;
}

function renderList(items = ITEMS(), snoozed = SNOOZED(), onStartSession = vi.fn()) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <InboxList items={items} snoozed={snoozed} onStartSession={onStartSession} />
    </QueryClientProvider>,
  );
  return onStartSession;
}

const row = (title: string) => screen.getByRole("row", { name: `Open ${title}` });
const urls = (calls: Call[]) => calls.map((c) => `${c.method} ${c.url}`);

beforeEach(() => {
  window.localStorage.clear();
  // Most cases are about code review work: start on the Code tab.
  window.localStorage.setItem("charles.inbox.tab", JSON.stringify({ tab: "code" }));
});
afterEach(() => vi.restoreAllMocks());

describe("InboxList sections", () => {
  it("splits the work into tabs, each in sections by next action, snoozed collapsed", () => {
    window.localStorage.removeItem("charles.inbox.tab");
    mockApi();
    renderList();
    const tabs = screen.getAllByRole("tab").map((t) => t.textContent);
    expect(tabs).toEqual(["Tasks1", "Code5", "Mentions1"]);
    expect(screen.getByRole("tab", { name: /Code/ }).querySelector('[title="1 new"]')).toBeInTheDocument();
    // Tasks is the first tab with open work.
    // The panel is modal: the tabs behind it are hidden from the accessibility tree.
    expect(screen.getByRole("tab", { name: /Tasks/, hidden: true })).toHaveAttribute("aria-selected", "true");
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["In progress"]);
    expect(screen.getByText("Write docs")).toBeInTheDocument();
    expect(screen.getAllByText("In progress", { exact: false }).length).toBeGreaterThan(0);
    // each tab has its own columns, under the same frame: title, what it is about, its state, then the action
    const headers = () => screen.getAllByRole("columnheader").map((h) => h.textContent).filter(Boolean);
    expect(headers()).toEqual(["Task", "Priority", "Epic", "Estimate", "Status"]);
    fireEvent.click(screen.getByRole("tab", { name: /Mentions/ }));
    expect(headers()).toEqual(["Comment", "Where", "Thread", "Why you"]);

    fireEvent.click(screen.getByRole("tab", { name: /Code/ }));
    expect(headers()).toEqual(["Merge request", "Project", "Size", "CI/CD", "Threads", "Approvals", "Branch"]);
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "As author",
      "As reviewer",
      "Opened by bots",
      "With sessions",
      "Snoozed",
    ]);
    expect(screen.getByRole("tab", { name: /Code/ }).querySelector('[title="1 new"]')).toBeInTheDocument();
    expect(screen.getByText("✗ Failed")).toBeInTheDocument();
    expect(screen.getAllByText("Dependency bot", { exact: false })).toHaveLength(2);
    expect(screen.getByText("Session working")).toBeInTheDocument(); // delegated item, out of Fix
    expect(screen.queryByText("Write docs")).toBeNull();
    expect(screen.queryByText("Later")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Collapse As author" }));
    expect(screen.queryByText("Fix CI")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select all in As author" })); // still there when collapsed
    expect(screen.getByText(/^\d+ selected$/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select all in As author" }));
    expect((JSON.parse(window.localStorage.getItem("charles.inbox.collapsed.v3") ?? "{}") as { author?: boolean }).author).toBe(true);
    expect(JSON.parse(window.localStorage.getItem("charles.inbox.tab") ?? "{}")).toEqual({ tab: "code" });

    fireEvent.click(screen.getByRole("tab", { name: /Mentions/ }));
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Waiting for your answer"]);
    expect(row("why?")).toBeInTheDocument();
  });

  it("excludes assigned issues from Code, including its count and snoozed items", () => {
    mockApi();
    renderList(
      [item({ id: 10, title: "Assigned issue", kind: "issue_assigned", payload: { ref: "g/app#10" } }), item({ id: 11, title: "MR", payload: { ref: "g/app!11" } })],
      [item({ id: 12, title: "Snoozed issue", kind: "issue_assigned", state: "snoozed", payload: { ref: "g/app#12" } })],
    );
    expect(screen.getByRole("tab", { name: /Code/ })).toHaveTextContent("1");
    expect(row("MR")).toBeInTheDocument();
    expect(screen.queryByRole("row", { name: "Open Assigned issue" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Expand Snoozed" })).toBeNull();
  });

  it("brings snoozed items back", async () => {
    const calls = mockApi();
    renderList();
    fireEvent.click(screen.getByRole("button", { name: "Expand Snoozed" }));
    fireEvent.click(within(row("Later")).getByRole("button", { name: "Unsnooze" }));
    await waitFor(() => expect(urls(calls)).toContain("POST /api/inbox/8/unsnooze"));
  });

  it("says when there is nothing to do", () => {
    window.localStorage.removeItem("charles.inbox.tab");
    mockApi();
    renderList([], []);
    expect(screen.getByText("Nothing to do.")).toBeInTheDocument();
    // No saved tab and nothing open anywhere: it starts on Code.
    expect(screen.getByRole("tab", { name: /Code/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByRole("button", { name: "Clear search and filters" })).toBeNull();
  });

  it("offers to clear the filters when they hide everything", () => {
    mockApi();
    renderList();
    fireEvent.change(screen.getByRole("textbox", { name: "Search the inbox" }), { target: { value: "no such thing" } });
    expect(screen.getByText("Nothing matches these filters.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear search and filters" }));
    expect(screen.getByRole("textbox", { name: "Search the inbox" })).toHaveValue("");
    expect(screen.getByText("Fix CI")).toBeInTheDocument();
    expect(JSON.parse(window.localStorage.getItem("charles.inbox.filter") ?? "{}")).toEqual({ project: "", source: "", q: "" });
  });
});

describe("InboxList approvals", () => {
  it("shows approved, pending, and unavailable MR states, and approved users in details", async () => {
    mockApi();
    renderList([
      item({ id: 20, title: "Approved MR", payload: { ref: "g/app!20", approvals_required: 2, approvals_left: 0, approved: true, approved_by: ["ana", "bob"] } }),
      item({ id: 21, title: "Pending MR", kind: "checks_failed", payload: { ref: "g/app!21", approvals_left: 1, approved: false, approved_by: ["ana"] } }),
      item({ id: 22, title: "No rule, nobody approved", payload: { ref: "g/app!22", approvals_required: 0, approvals_left: 0, approved: true, approved_by: [] } }),
      item({ id: 25, title: "No rule, approved", payload: { ref: "g/app!25", approvals_required: 0, approvals_left: 0, approved: true, approved_by: ["ana"] } }),
      item({ id: 26, title: "Pending, nobody yet", payload: { ref: "g/app!26", approvals_required: 1, approvals_left: 1, approved: false } }),
      item({ id: 23, title: "Missing approvals", payload: { ref: "g/app!23" } }),
      item({ id: 24, title: "Issue", kind: "issue_assigned", payload: { ref: "g/app#24", approvals_left: 0, approved: true } }),
    ], []);
    expect(within(row("Approved MR")).getByText("2/2")).toBeInTheDocument();
    expect(within(row("Pending MR")).getByText("1 left")).toBeInTheDocument();
    expect(within(row("No rule, nobody approved")).getByText("None")).toBeInTheDocument();
    expect(within(row("No rule, approved")).getByText("Approved")).toBeInTheDocument();
    fireEvent.mouseOver(within(row("No rule, nobody approved")).getByText("None"));
    expect(await screen.findByText("No approvals yet")).toBeInTheDocument();
    fireEvent.mouseOut(within(row("No rule, nobody approved")).getByText("None"));
    await waitFor(() => expect(screen.queryByText("No approvals yet")).toBeNull());
    fireEvent.mouseOver(within(row("Pending, nobody yet")).getByText("1 left"));
    expect(await screen.findByText("No approvals yet")).toBeInTheDocument();
    expect(within(row("Missing approvals")).getAllByRole("cell")[7]).toHaveTextContent(/^-$/);
    expect(screen.queryByRole("row", { name: "Open Issue" })).toBeNull();
    fireEvent.mouseOver(within(row("Approved MR")).getByText("2/2"));
    expect(await screen.findByText("Approved by: ana, bob")).toBeInTheDocument();
    fireEvent.mouseOut(within(row("Approved MR")).getByText("2/2"));
    await waitFor(() => expect(screen.queryByText("Approved by: ana, bob")).toBeNull());
    fireEvent.mouseOver(within(row("Pending MR")).getByText("1 left"));
    expect(await screen.findByText("Approved by: ana")).toBeInTheDocument();
    fireEvent.click(row("Approved MR"));
    const panel = screen.getByRole("region", { name: "Item details" });
    expect(within(panel).getByText("Approvals needed")).toBeInTheDocument();
    expect(within(panel).getByText("Approved by")).toBeInTheDocument();
    expect(within(panel).getByText("ana, bob")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close details" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Item details" })).toBeNull());
    fireEvent.click(row("Missing approvals"));
    expect(within(screen.getByRole("region", { name: "Item details" })).queryByText("Approved by")).toBeNull();
  });
});

describe("InboxList branch state", () => {
  it("sums conflicts and rebase up in one column, the detail on hover and in details", async () => {
    mockApi();
    renderList([
      item({ id: 30, title: "Both", payload: { ref: "g/app!30", conflicts: true, merge_status: "conflict", behind: 8, target_branch: "main" } }),
      item({ id: 31, title: "Status only", payload: { ref: "g/app!31", merge_status: "need_rebase", behind: null } }),
      item({ id: 32, title: "Current", payload: { ref: "g/app!32", merge_status: "mergeable", behind: 0, target_branch: "main" } }),
      item({ id: 33, title: "No data", payload: { ref: "g/app!33" } }),
    ], []);
    expect(within(row("Both")).getAllByRole("cell")[8]).toHaveTextContent("Conflicts");
    expect(within(row("Status only")).getAllByRole("cell")[8]).toHaveTextContent("Rebase");
    expect(within(row("Current")).getAllByRole("cell")[8]).toHaveTextContent("Up to date");
    expect(within(row("No data")).getAllByRole("cell")[8]).toHaveTextContent(/^-$/);
    fireEvent.mouseOver(within(row("Both")).getByText("Conflicts"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Conflicts with main; 8 commits behind main");
    fireEvent.mouseOut(within(row("Both")).getByText("Conflicts"));
    fireEvent.click(row("Both"));
    const facts = within(screen.getByRole("region", { name: "Item details" }));
    expect(facts.getByText("Merge state")).toBeInTheDocument();
    expect(facts.getByText("Conflicts with main; 8 commits behind main")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close details" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Item details" })).toBeNull());
    fireEvent.click(row("No data"));
    expect(within(screen.getByRole("region", { name: "Item details" })).queryByText("Merge state")).toBeNull();
  });
});

describe("InboxList one row per merge request", () => {
  it("shows an MR once, offers the other sessions in its menu, and acts on all its items", async () => {
    const calls = mockApi();
    const onStartSession = vi.fn();
    const mr = { ref: "g/app!40", ci: "failed", threads: 2, conflicts: true, updated_at: "2026-11-17T07:00:00Z" };
    renderList([
      item({ id: 40, kind: "checks_failed", title: "Draft: feat: one MR", unread: true, payload: { ...mr, draft: true } }),
      item({ id: 41, kind: "changes_requested", title: "Draft: feat: one MR", payload: { ...mr, draft: true } }),
      item({ id: 42, kind: "merge_conflict", title: "Draft: feat: one MR", payload: { ...mr, draft: true } }),
      item({ id: 43, source: "notion_tasks", kind: "notion_task", title: "The task", project: null, payload: { task_id: "T-1", status: "Review" } }),
    ], [], onStartSession);
    expect(screen.getAllByRole("row", { name: /^Open feat: one MR/ })).toHaveLength(1);
    expect(within(row("feat: one MR")).getByText("Draft")).toBeInTheDocument();
    expect(within(row("feat: one MR")).queryByText(/You ·/)).toBeNull();
    expect(screen.getByRole("tab", { name: /Code/ })).toHaveTextContent("Code1");
    fireEvent.click(within(row("feat: one MR")).getByRole("button", { name: "More actions" }));
    fireEvent.click(screen.getByText("Start a session: Resolve conflicts"));
    expect(onStartSession).toHaveBeenCalledWith(expect.objectContaining({ id: 42 }));
    fireEvent.click(within(row("feat: one MR")).getByRole("button", { name: "More actions" }));
    fireEvent.click(screen.getByText("Done"));
    await waitFor(() => expect(calls.filter((c) => c.url.endsWith("/done")).map((c) => c.url).sort()).toEqual(["/api/inbox/40/done", "/api/inbox/41/done", "/api/inbox/42/done"]));
  });

  it("links a task to each merge request once", () => {
    mockApi();
    const mr = (id: number, kind: string) => item({ id, kind, title: "feat: x (TK-1)", payload: { ref: "g/app!50" } });
    renderList([
      mr(50, "checks_failed"),
      mr(51, "changes_requested"),
      item({ id: 52, source: "notion_tasks", kind: "notion_task", title: "The task", project: null, payload: { task_id: "TK-1", status: "Review" } }),
    ], []);
    fireEvent.click(screen.getByRole("tab", { name: /Tasks/ }));
    expect(within(row("The task")).getAllByText("!50")).toHaveLength(1);
  });
});

describe("InboxList details", () => {
  it("opens a focused row with Enter or Space, but not when a child control has focus", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: true, media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
    mockApi();
    renderList();
    fireEvent.keyDown(row("Fix CI"), { key: "Enter" });
    expect(screen.getByRole("region", { name: "Item details" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close details" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Item details" })).toBeNull());
    fireEvent.keyDown(row("Fix CI"), { key: " " });
    expect(screen.getByRole("region", { name: "Item details" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close details" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Item details" })).toBeNull());
    fireEvent.keyDown(within(row("Fix CI")).getByRole("checkbox"), { key: "Enter" });
    expect(screen.queryByRole("region", { name: "Item details" })).toBeNull();
    vi.unstubAllGlobals();
  });

  it("moves to the previous and next item without closing, and closes on Escape", async () => {
    mockApi();
    renderList();
    fireEvent.click(row("Fix CI"));
    const panel = () => screen.getByRole("region", { name: "Item details" });
    const title = () => within(panel()).getByRole("heading", { level: 2 }).textContent;
    const first = title();
    const next = within(panel()).getByRole("button", { name: "Next" });
    const prev = within(panel()).getByRole("button", { name: "Previous" });
    if (!(next as HTMLButtonElement).disabled) {
      fireEvent.click(next);
      expect(title()).not.toBe(first);
      fireEvent.click(within(panel()).getByRole("button", { name: "Previous" }));
    } else {
      fireEvent.click(prev);
      expect(title()).not.toBe(first);
      fireEvent.click(within(panel()).getByRole("button", { name: "Next" }));
    }
    expect(title()).toBe(first);
    fireEvent.keyDown(panel(), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("region", { name: "Item details" })).toBeNull());
  });

  it("opens the details in place, marks them read, and shows the session output", async () => {
    const calls = mockApi();
    const opened = vi.spyOn(window, "open").mockImplementation(() => null);
    renderList();
    fireEvent.click(row("Review me"));
    const details = screen.getByRole("region", { name: "Item details" });
    expect(within(details).getByText("ana")).toBeInTheDocument();
    expect(within(details).getByRole("link", { name: /Open in GitLab/ })).toHaveAttribute("href", "https://gl/g/app/-/merge_requests/1");
    expect(opened).not.toHaveBeenCalled(); // the row no longer leaves Charles
    await waitFor(() => expect(calls[0]).toEqual({ method: "POST", url: "/api/inbox/seen", body: { ids: [2], seen: true } }));
    fireEvent.click(within(details).getByRole("button", { name: "Close details" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Item details" })).toBeNull());

    fireEvent.click(await waitFor(() => row("Delegated")));
    const delegated = screen.getByRole("region", { name: "Item details" });
    expect(within(delegated).getByText(/Fixed the tests/)).toBeInTheDocument();
    fireEvent.click(within(delegated).getByRole("button", { name: "Done" }));
    await waitFor(() => expect(urls(calls)).toContain("POST /api/inbox/6/done"));
  });

  it("acts from the details: session, snooze, read state", async () => {
    const calls = mockApi();
    const onStart = renderList();
    fireEvent.click(screen.getByRole("tab", { name: /Mentions/ }));
    fireEvent.click(row("Spec: why?".replace("Spec: ", "")));
    const details = screen.getByRole("region", { name: "Item details" });
    expect(within(details).getByText("carl")).toBeInTheDocument();
    fireEvent.click(within(details).getByRole("button", { name: "Draft a reply" })); // the session that fits a comment
    expect(onStart).toHaveBeenCalled();
    fireEvent.click(within(details).getByRole("button", { name: "Mark unread" }));
    fireEvent.click(within(details).getByRole("button", { name: "Snooze" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: /Tomorrow 9:00/ }));
    await waitFor(() => expect(urls(calls)).toEqual(["POST /api/inbox/seen", "POST /api/inbox/5/snooze"]));
    expect(calls[0]!.body).toEqual({ ids: [5], seen: false });
  });

  it("shows the details beside the list on wide screens, and unsnooze there", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: true, media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
    const calls = mockApi();
    renderList();
    fireEvent.click(screen.getByRole("button", { name: "Expand Snoozed" }));
    fireEvent.click(row("Later"));
    const details = screen.getByRole("region", { name: "Item details" });
    expect(within(details).getByText(/Snoozed until/)).toBeInTheDocument();
    fireEvent.click(within(details).getByRole("button", { name: "Unsnooze" }));
    await waitFor(() => expect(urls(calls)).toContain("POST /api/inbox/8/unsnooze"));
    vi.unstubAllGlobals();
  });
});

describe("InboxList filters and selection", () => {
  it("filters by text and project within the tab, remembered for next time", async () => {
    mockApi();
    renderList();
    fireEvent.change(screen.getByRole("textbox", { name: "Search the inbox" }), { target: { value: "bump" } });
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Opened by bots"]);
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Project/ }));
    fireEvent.click(await screen.findByRole("option", { name: "g/web" }));
    expect(screen.queryByText("Bump lodash")).toBeNull();
    expect(screen.getByText("Bump react")).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: /Source/ })).toBeNull();
    fireEvent.click(screen.getByRole("tab", { name: /Mentions/ }));
    expect(screen.getByText("Nothing matches these filters.")).toBeInTheDocument();
    expect(JSON.parse(window.localStorage.getItem("charles.inbox.filter") ?? "{}")).toEqual({ project: "g/web", source: "", q: "bump" });
    fireEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    fireEvent.click(screen.getByRole("tab", { name: /Code/ }));
    expect(screen.getByText("Fix CI")).toBeInTheDocument();
  });

  it("acts on a selection: whole section, done, snooze, read, unread", async () => {
    const calls = mockApi();
    renderList();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select all in Opened by bots" }));
    expect(screen.getByText("2 selected")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Bump react" }));
    expect(screen.getByRole("checkbox", { name: "Select all in Opened by bots" })).toHaveAttribute("data-indeterminate", "true");
    fireEvent.click(screen.getByRole("checkbox", { name: "Select all in Opened by bots" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Select all in Opened by bots" }));
    expect(screen.queryByText(/selected$/)).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Fix CI" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Review me" }));
    fireEvent.click(screen.getByRole("button", { name: "Mark read" }));
    fireEvent.click(screen.getByRole("button", { name: "Mark unread" }));
    fireEvent.click(screen.getByRole("button", { name: "Snooze" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: /3 hours/ }));
    await waitFor(() => expect(urls(calls)).toContain("POST /api/inbox/2/snooze"));
    expect(urls(calls)).toEqual(["POST /api/inbox/seen", "POST /api/inbox/seen", "POST /api/inbox/1/snooze", "POST /api/inbox/2/snooze"]);
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Fix CI" }));
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    await waitFor(() => expect(urls(calls)).toContain("POST /api/inbox/1/done"));
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Fix CI" }));
    fireEvent.click(screen.getByRole("button", { name: "Clear selection" }));
    expect(screen.queryByText(/selected$/)).toBeNull();
  });

  it("row menu: snooze, read state, done, session; applies to the selection it belongs to", async () => {
    const calls = mockApi();
    const onStart = renderList();
    fireEvent.click(within(row("Fix CI")).getByRole("button", { name: "More actions" }));
    expect(screen.queryByRole("menuitem", { name: /Start a session/ })).toBeNull(); // already its primary action
    fireEvent.click(screen.getByRole("menuitem", { name: "Snooze…" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: /Monday/ }));
    fireEvent.click(within(row("Review me")).getByRole("button", { name: "More actions" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Mark as read" }));
    fireEvent.click(within(row("Review me")).getByRole("button", { name: "More actions" }));
    // someone else's MR: the row reviews it (a session), so Approve is in the menu, not a session
    expect(await screen.findByRole("menuitem", { name: "Approve…" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: /Start a session/ })).toBeNull();
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    fireEvent.click(within(row("Bump lodash")).getByRole("button", { name: "More actions" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Start session" }));
    expect(onStart).toHaveBeenCalled();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Bump lodash" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Bump react" }));
    fireEvent.click(within(row("Bump react")).getByRole("button", { name: "More actions" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Done" }));
    await waitFor(() => expect(urls(calls)).toContain("POST /api/inbox/4/done"));
    expect(urls(calls)).toEqual(["POST /api/inbox/1/snooze", "POST /api/inbox/seen", "POST /api/inbox/3/done", "POST /api/inbox/4/done"]);
    fireEvent.click(screen.getByRole("button", { name: "Expand Snoozed" }));
    fireEvent.click(within(row("Later")).getByRole("button", { name: "More actions" }));
    expect(screen.queryByRole("menuitem", { name: "Snooze…" })).toBeNull();
  });
});

describe("InboxList errors", () => {
  it("shows API failures of quick actions", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(JSON.stringify({ detail: "Item not found" }), { status: 404 }));
    renderList();
    fireEvent.click(within(row("Fix CI")).getByRole("button", { name: "More actions" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Done" }));
    expect(await screen.findByText("Item not found")).toBeInTheDocument();
  });

  it("shows a failure that is not an Error, and closes the notice", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => Promise.reject("Network down")); // eslint-disable-line @typescript-eslint/prefer-promise-reject-errors -- a non-Error rejection is the case under test
    renderList();
    fireEvent.click(within(row("Fix CI")).getByRole("button", { name: "More actions" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Done" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Network down");
    fireEvent.click(within(alert).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  });
});

describe("InboxList selection across refreshes", () => {
  it("still acts on a selected item that left the list", async () => {
    const calls = mockApi();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = (items: ItemOut[]) => (
      <QueryClientProvider client={client}>
        <InboxList items={items} snoozed={[]} onStartSession={vi.fn()} />
      </QueryClientProvider>
    );
    const { rerender } = render(view(ITEMS()));
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Fix CI" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "Select Review me" }));
    // A refresh drops Fix CI (closed elsewhere) while it is still selected.
    rerender(view(ITEMS().filter((i) => i.id !== 1)));
    expect(screen.getByText("2 selected")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    await waitFor(() => expect(urls(calls)).toEqual(["POST /api/inbox/1/done", "POST /api/inbox/2/done"]));
  });
});

describe("InboxList proposals", () => {
  const proposal = (over: Partial<ProposalOut> = {}): ProposalOut => ({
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

  function mockProposals(list: ProposalOut[], fail = false) {
    const calls: Call[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = requestUrl(input);
      const method = init?.method ?? "GET";
      if (method !== "GET") calls.push({ method, url, body: requestBody(init) ?? null });
      if (fail && method !== "GET") return new Response(JSON.stringify({ detail: "Not waiting for an answer" }), { status: 409 });
      if (url === "/api/proposals") return new Response(JSON.stringify(list), { status: 200 });
      return new Response(url === "/api/providers" ? "[]" : JSON.stringify(proposal()), { status: 200 });
    });
    return calls;
  }

  const mr = item({ id: 60, kind: "changes_requested", title: "feat: new shape", payload: { ref: "g/app!60", threads: 1 } });

  it("marks the MR with Decide; it opens the options, Send answers with the pick and the words", async () => {
    const calls = mockProposals([proposal(), proposal({ id: 6, title: "Second" })]);
    renderList([mr, ...ITEMS().filter((i) => i.id === 1)], []);
    // The row says Decide once proposals load.
    await screen.findByRole("button", { name: "Decide (2)" });
    const decide = within(row("feat: new shape")).getByRole("button", { name: "Decide (2)" });
    fireEvent.click(decide);
    const chat = within(screen.getByRole("region", { name: "Proposal: Rollout of the new shape" }));
    expect(chat.getByText("Recommended")).toBeInTheDocument();
    expect(chat.getByRole("radio", { name: /Alias for one release.*Both names work until 2\.0/ })).toBeInTheDocument();
    expect(chat.getByRole("link", { name: /Open thread/ })).toHaveAttribute("href", "https://gl/g/app/-/merge_requests/60#note_1");
    expect(chat.getByRole("button", { name: "Send" })).toBeDisabled();
    fireEvent.click(chat.getByRole("radio", { name: /Alias for one release/ }));
    expect(chat.getByRole("radio", { name: /Alias for one release/ })).toHaveAttribute("aria-checked", "true");
    fireEvent.change(chat.getByLabelText("Option 2, and anything to add"), { target: { value: " two weeks only " } });
    fireEvent.click(chat.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(calls).toContainEqual({ method: "POST", url: "/api/proposals/5/answer", body: { option: 2, text: "two weeks only" } }));
    fireEvent.click(chat.getByRole("radio", { name: /Hard cutover/ }));
    fireEvent.click(chat.getByRole("radio", { name: /Hard cutover/ }));  // a second click clears the pick
    expect(chat.getByLabelText("Your answer or a question")).toBeInTheDocument();
    fireEvent.click(chat.getByRole("button", { name: "Mark resolved" }));
    await waitFor(() => expect(calls).toContainEqual({ method: "POST", url: "/api/proposals/5/resolve", body: { by: "user" } }));
    // Done on the MR closes its open proposals too, so nothing waits unseen.
    fireEvent.click(screen.getByRole("button", { name: "Close details" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Item details" })).toBeNull());
    fireEvent.click(within(row("feat: new shape")).getByRole("button", { name: "More actions" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Done" }));
    await waitFor(() => expect(calls).toContainEqual({ method: "POST", url: "/api/proposals/6/resolve", body: { by: "user" } }));
    expect(calls).toContainEqual({ method: "POST", url: "/api/inbox/60/done", body: null });
  });

  it("shows the chat and the session while an agent works on the answer, and errors", async () => {
    mockProposals(
      [
        proposal({
          status: "answered",
          run: { id: 9, cli: "claude", status: "running", session_id: 4, agent_id: null, prompt_id: null, prompt_version: null, created_at: "2026-11-17T09:00:00Z", finished_at: null, result: null },
          messages: [
            { role: "user", text: "Option 2: Alias for one release", at: "2026-11-17T09:00:00Z", option: 1 },
            { role: "agent", text: "**Done**: pushed `abc123`", at: "2026-11-17T09:05:00Z" },
          ],
        }),
        proposal({ id: 7, ref: "g/app!61", title: "Other" }),
      ],
      true,
    );
    renderList([mr, item({ id: 61, kind: "changes_requested", title: "feat: other", payload: { ref: "g/app!61" } })], []);
    // Answered: a session works on it, so the row is not waiting for you.
    await waitFor(() => within(row("feat: other")).getByRole("button", { name: "Decide" }));
    expect(within(row("feat: other")).getByRole("button", { name: "Decide" })).toBeInTheDocument();
    expect(within(row("feat: new shape")).queryByRole("button", { name: /Decide/ })).toBeNull();
    fireEvent.click(row("feat: new shape"));
    const chat = within(screen.getByRole("region", { name: "Proposal: Rollout of the new shape" }));
    expect(chat.getByText("An agent is working on your answer")).toBeInTheDocument();
    expect(chat.getByRole("link", { name: "Open session" })).toHaveAttribute("href", expect.stringContaining("4"));
    expect(chat.getByText("Option 2: Alias for one release")).toBeInTheDocument();
    expect(chat.getByText("Done")).toBeInTheDocument();
    expect(chat.queryByRole("button", { name: "Send" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Close details" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Item details" })).toBeNull());
    fireEvent.click(within(row("feat: other")).getByRole("button", { name: "Decide" }));
    const other = within(await screen.findByRole("region", { name: "Proposal: Other" }));
    fireEvent.change(other.getByLabelText("Your answer or a question"), { target: { value: "why?" } });
    fireEvent.click(other.getByRole("button", { name: "Send" }));
    expect(await other.findByText("Not waiting for an answer")).toBeInTheDocument();
  });
  it("opens an item's details on its tab when asked from outside (Your call)", async () => {
    mockProposals([]);
    const task = item({ id: 70, source: "notion_tasks", kind: "notion_task", title: "Write the plan", payload: { ref: "page-1" } });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = (focus: { id: number } | null) => (
      <QueryClientProvider client={client}>
        <InboxList items={[mr, task]} snoozed={[]} onStartSession={vi.fn()} focus={focus} />
      </QueryClientProvider>
    );
    const { rerender } = render(view(null));
    expect(screen.queryByRole("region", { name: "Item details" })).toBeNull();
    rerender(view({ id: 70 }));  // the saved tab is Code: it moves to Tasks
    expect(await screen.findByRole("region", { name: "Item details" })).toHaveTextContent("Write the plan");
    // The panel is modal: the tabs behind it are hidden from the accessibility tree.
    expect(screen.getByRole("tab", { name: /Tasks/, hidden: true })).toHaveAttribute("aria-selected", "true");
  });

  it("ignores a request to open an item it does not have, and a cleared request", () => {
    mockProposals([]);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = (focus: { id: number } | null) => (
      <QueryClientProvider client={client}>
        <InboxList items={[mr]} snoozed={[]} onStartSession={vi.fn()} focus={focus} />
      </QueryClientProvider>
    );
    const { rerender } = render(view({ id: 999 }));
    rerender(view({ id: 404 }));
    expect(screen.queryByRole("region", { name: "Item details" })).toBeNull();
    rerender(view(null));
    expect(screen.queryByRole("region", { name: "Item details" })).toBeNull();
    expect(screen.getByRole("tab", { name: /Code/ })).toHaveAttribute("aria-selected", "true");
  });
});
