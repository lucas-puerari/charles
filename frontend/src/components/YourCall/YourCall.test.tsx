import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import type { ItemOut, ProposalOut, SessionOut } from "@/lib/api";
import { presented } from "@/test-utils/items";

import { YourCall } from "@/components/YourCall";
import { requestBody, requestUrl } from "@/test-utils/fetch";

interface Call { method: string; url: string; body: unknown }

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

const session = (over: Partial<SessionOut> = {}): SessionOut => ({
  id: 3,
  cli: "claude",
  external_id: "abc",
  project_dir: "/w/charles",
  title: "Fix login",
  model: null,
  status: "waiting",
  online: true,
  origin: "terminal",
  started_at: null,
  last_event_at: "2026-11-17T07:00:00Z",
  turns: 1,
  requests: 1,
  tokens_in: 0,
  tokens_out: 0,
  cache_read: 0,
  cache_write: 0,
  context_tokens: 0,
  context_window: null,
  cost: 0,
  resume_command: null,
  controllable: false,
  activity: "online",
  trigger: "manual",
  source: "external",
  schedule_id: null,
  ...over,
});

const mr: ItemOut = presented({
  id: 60,
  source: "gitlab",
  kind: "changes_requested",
  title: "feat: new shape",
  url: "https://gl/g/app/-/merge_requests/60",
  project: "g/app",
  state: "open",
  snooze_until: null,
  payload: { ref: "g/app!60" },
  first_seen_at: "2026-11-17T08:00:00Z",
  updated_at: "2026-11-17T08:00:00Z",
  run: null,
  actions: [],
  unread: false,
});

function mockApi(next: () => ProposalOut[] = () => []) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const method = init?.method ?? "GET";
    if (method !== "GET") calls.push({ method, url: requestUrl(input), body: requestBody(init) ?? null });
    const url = requestUrl(input);
    if (url.startsWith("/api/sessions/")) return new Response(JSON.stringify({ items: [], total: 0, offset: 0 }), { status: 200 });
    return new Response(JSON.stringify(method === "GET" ? next() : proposal()), { status: 200 });
  });
  return calls;
}

function renderCall(props: Partial<Parameters<typeof YourCall>[0]> = {}) {
  const onOpenItem = vi.fn();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const ui = (over: Partial<Parameters<typeof YourCall>[0]> = {}) => (
    <QueryClientProvider client={client}>
      <YourCall proposals={[]} sessions={[]} items={[]} onOpenItem={onOpenItem} {...props} {...over} />
    </QueryClientProvider>
  );
  const view = render(ui());
  return { onOpenItem, rerender: (over: Partial<Parameters<typeof YourCall>[0]>) => view.rerender(ui(over)) };
}

const decision = (title: string) => within(screen.getByRole("group", { name: `Decision: ${title}` }));

describe("YourCall", () => {
  it("shows nothing when no decision waits", () => {
    mockApi();
    renderCall({ sessions: [session({ status: "running" })] });
    expect(screen.queryByRole("region", { name: "Needs you" })).toBeNull();
  });

  it("gathers every decision across sources, with references, waiting for you first", () => {
    mockApi();
    const { onOpenItem } = renderCall({
      items: [mr],
      sessions: [session(), session({ id: 4, status: "running", title: "Busy" })],
      proposals: [
        proposal({ id: 8, kind: "run", ref: "run-12", project: "ops", url: "https://docs.example/plan", title: "Which format?", source: null, item_kind: null, run: { id: 7, cli: "claude", status: "done", session_id: 4, agent_id: null, prompt_id: null, prompt_version: null, created_at: "2026-11-17T09:00:00Z", finished_at: null, result: null } }),
        proposal({ id: 9, ref: "g/app!99", title: "MR that left the inbox", status: "answered", created_at: "2026-11-17T06:00:00Z", run: { id: 9, cli: "claude", status: "running", session_id: 4, agent_id: null, prompt_id: null, prompt_version: null, created_at: "2026-11-17T09:00:00Z", finished_at: null, result: null } }),
        proposal({ id: 10, kind: "run", ref: "page-1", project: "Ops", source: "notion_tasks", item_kind: "notion_task", title: "Task call", created_at: "2026-11-17T09:00:00Z" }),
        proposal({ id: 11, title: "On a listed MR", created_at: "2026-11-17T07:30:00Z" }),
      ],
    });
    const section = within(screen.getByRole("region", { name: "Needs you" }));
    expect(section.getByText("4 waiting for you")).toBeInTheDocument();
    expect(section.getByText("· 1 in progress")).toBeInTheDocument();
    // Oldest first, across sources; one you answered comes after them, in progress. A running session is no decision.
    expect(section.getAllByRole("group").map((g) => g.getAttribute("aria-label"))).toEqual([
      "Decision: Fix login",
      "Decision: On a listed MR",
      "Decision: Which format?",
      "Decision: Task call",
      "Decision: MR that left the inbox",
    ]);
    expect(decision("MR that left the inbox").getByText("In progress")).toBeInTheDocument();
    expect(decision("MR that left the inbox").getByRole("button", { name: "Open" })).toBeInTheDocument();
    expect(decision("On a listed MR").getByRole("button", { name: "Decide" })).toBeInTheDocument();
    expect(decision("Fix login").getByText(/Session waiting for you · claude/)).toBeInTheDocument();
    expect(decision("Which format?").getByText("from a run, no inbox item")).toBeInTheDocument();
    expect(decision("Which format?").getByRole("link", { name: /Link/ })).toHaveAttribute("href", "https://docs.example/plan");
    expect(decision("Task call").getByText("its item left the inbox")).toBeInTheDocument();
    expect(section.queryByText(/Mark resolved/)).toBeNull();
    // The session of the run that asked.
    expect(decision("Which format?").getByRole("link", { name: "Session" })).toHaveAttribute("href", expect.stringContaining("4"));
    expect(decision("On a listed MR").getByRole("link", { name: /Thread/ })).toHaveAttribute("href", "https://gl/g/app/-/merge_requests/60#note_1");
    // A reference to a listed item opens it in the work list.
    fireEvent.click(decision("On a listed MR").getByRole("button", { name: "!60 feat: new shape" }));
    expect(onOpenItem).toHaveBeenCalledWith(mr);
  });

  it("tells a decision the agent wrote back on from a new one, and shows one in progress alone", async () => {
    mockApi();
    const { rerender } = renderCall({
      proposals: [
        proposal({
          id: 16,
          title: "Publish the type first",
          messages: [
            { role: "user", text: "Option 1: Publish core first", at: "2026-11-17T08:10:00Z", option: 0 },
            { role: "agent", text: "core 0.4.0 is not published:\nopen its MR?", at: "2026-11-17T08:12:00Z", run_id: 3 },
          ],
        }),
      ],
    });
    const replied = decision("Publish the type first");
    expect(replied.getByText("Agent replied")).toBeInTheDocument();
    expect(replied.getByText("core 0.4.0 is not published: open its MR?")).toBeInTheDocument();
    fireEvent.click(replied.getByRole("button", { name: "Reply" }));
    expect(within(await screen.findByRole("region", { name: "Proposal details" })).getByText("Needs you")).toBeInTheDocument();
    rerender({
      proposals: [
        proposal({ id: 16, title: "Publish the type first", status: "answered", updated_at: "2026-11-17T09:00:00Z" }),
        proposal({ id: 17, title: "Earlier answer", status: "answered", updated_at: "2026-11-17T08:00:00Z" }),
      ],
    });
    expect(within(screen.getByRole("region", { name: "Proposal details" })).getByText("In progress")).toBeInTheDocument();
    // Behind the open panel (hidden from the accessibility tree while it is open): nothing waits, one in progress.
    const section = within(screen.getByRole("region", { name: "Needs you", hidden: true }));
    expect(section.getByText("0 waiting for you")).toBeInTheDocument();
    expect(section.getByText("· 2 in progress")).toBeInTheDocument();
    // The one answered first comes first.
    const groups = section.getAllByRole("group", { hidden: true });
    expect(groups.map((g) => g.getAttribute("aria-label"))).toEqual(["Decision: Earlier answer", "Decision: Publish the type first"]);
    fireEvent.click(within(section.getByRole("group", { name: "Decision: Earlier answer", hidden: true })).getByRole("button", { name: "Open", hidden: true }));
    expect(await within(screen.getByRole("region", { name: "Proposal details" })).findByText("Earlier answer")).toBeInTheDocument();
  });

  it("keeps a decision that waits on someone else out of your count, saying on what", async () => {
    mockApi();
    renderCall({
      proposals: [
        proposal({ id: 18, title: "Publish core first", status: "waiting", messages: [
        { role: "user", text: "Option 1", at: "2026-11-17T08:10:00Z" },
        { role: "agent", text: "Waiting on: merge of g/lib!156\n by a maintainer", at: "2026-11-17T08:12:00Z", waiting: true },
        { role: "agent", text: "Opened g/lib!156.", at: "2026-11-17T08:13:00Z", run_id: 3 },
      ] }),
        proposal({ id: 19, title: "Being done", status: "answered" }),
      ],
    });
    const section = within(screen.getByRole("region", { name: "Needs you" }));
    expect(section.getByText("0 waiting for you")).toBeInTheDocument();
    expect(section.getByText("· 1 waiting on others")).toBeInTheDocument();
    // In progress first, then what waits on others.
    expect(section.getAllByRole("group").map((g) => g.getAttribute("aria-label"))).toEqual(["Decision: Being done", "Decision: Publish core first"]);
    const parked = decision("Publish core first");
    expect(parked.getByText("Waiting on others")).toBeInTheDocument();
    expect(parked.getByText("merge of g/lib!156 by a maintainer")).toBeInTheDocument();
    expect(parked.queryByRole("button", { name: /Decide|Reply/ })).toBeNull();
    fireEvent.click(parked.getByRole("button", { name: "Open" }));
    const panel = within(await screen.findByRole("region", { name: "Proposal details" }));
    expect(panel.getAllByText("Waiting on others").length).toBeGreaterThan(0);
  });

  it("names a thread not in the inbox by its ref, without repeating the project", () => {
    mockApi();
    renderCall({
      proposals: [
        proposal({ id: 14, ref: "g/app!77", title: "Gone MR", created_at: "2026-11-17T06:00:00Z" }),
        proposal({ id: 15, ref: "other/lib!3", title: "Elsewhere", created_at: "2026-11-17T07:00:00Z" }),
      ],
    });
    expect(decision("Gone MR").getByText("!77 (not in the inbox)")).toBeInTheDocument();
    expect(decision("Elsewhere").getByText("other/lib!3 (not in the inbox)")).toBeInTheDocument();
  });

  it("marks a decision of a run with no provider by the robot, not a logo", () => {
    mockApi();
    renderCall({ proposals: [proposal({ id: 13, brand: null, source_name: null, title: "From a run" })] });
    expect(decision("From a run").queryByRole("img")).toBeNull();
  });

  it("answers a proposal in the side panel and a waiting session in its conversation", async () => {
    const calls = mockApi();
    renderCall({ items: [mr], sessions: [session()], proposals: [proposal()] });
    fireEvent.click(decision("Rollout of the new shape").getByRole("button", { name: "Decide" }));
    const panel = within(await screen.findByRole("region", { name: "Proposal details" }));
    expect(panel.getByRole("radio", { name: /Alias for one release.*Both names work until 2\.0/ })).toBeInTheDocument();
    fireEvent.click(panel.getByRole("radio", { name: /Hard cutover/ }));
    fireEvent.click(panel.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(calls).toContainEqual({ method: "POST", url: "/api/proposals/5/answer", body: { option: 1 } }));
    // Answered: the panel closes by itself.
    await waitFor(() => expect(screen.queryByRole("region", { name: "Proposal details" })).toBeNull());
    expect(decision("Rollout of the new shape").queryByRole("button", { name: /Mark resolved/ })).toBeNull();
    fireEvent.click(decision("Fix login").getByRole("button", { name: "Answer" }));
    expect(await screen.findByRole("button", { name: /Close/ })).toBeInTheDocument();
  });

  it("drops a pick made on options the agent has since replaced", async () => {
    const calls = mockApi();
    const { rerender } = renderCall({ proposals: [proposal()] });
    fireEvent.click(decision("Rollout of the new shape").getByRole("button", { name: "Decide" }));
    const chat = within(within(await screen.findByRole("region", { name: "Proposal details" })).getByRole("region", { name: "Proposal: Rollout of the new shape" }));
    fireEvent.click(chat.getByRole("radio", { name: /Alias for one release/ }));
    fireEvent.change(chat.getByLabelText("Option 2, and anything to add"), { target: { value: "keep me" } });
    // The agent asks again with new options: the old pick no longer counts, the words stay.
    rerender({ proposals: [proposal({ updated_at: "2026-11-17T10:00:00Z", options: [{ label: "New A", detail: null }, { label: "New B", detail: null }] })] });
    expect(await chat.findByRole("radio", { name: /New B/ })).toHaveAttribute("aria-checked", "false");
    expect(chat.getByLabelText("Your answer or a question")).toHaveValue("keep me");
    expect(calls).toEqual([]);
  });

  it("leaves out what a decision does not have, and closes a session's conversation", async () => {
    mockApi();
    const task: ItemOut = { ...mr, id: 61, source: "notion_tasks", kind: "notion_task", title: "A task", payload: {} }; // no ref: matches no decision
    renderCall({
      items: [task, mr],
      sessions: [session({ title: null, model: "claude-opus-5-5", last_event_at: null })],
      proposals: [proposal({ id: 12, kind: "run", ref: "page-2", project: "", url: null, source: "notion_tasks", brand: "notion", item_kind: "notion_task", title: "Bare" })],
    });
    // A session with no activity time waits the longest: it comes first.
    expect(screen.getAllByRole("group").map((g) => g.getAttribute("aria-label"))).toEqual(["Decision: Untitled session", "Decision: Bare"]);
    expect(decision("Untitled session").getByLabelText("References")).toHaveTextContent(/^Session waiting for you · claude · Opus 5\.5 · w\/charles$/);
    const refs = decision("Bare").getByLabelText("References");
    expect(refs.textContent).toMatch(/^its item left the inbox·/); // no project before it
    expect(within(refs).queryByRole("link")).toBeNull(); // no thread or page to open
    expect(decision("Bare").getByRole("img", { name: "Notion" })).toBeInTheDocument();

    fireEvent.click(decision("Untitled session").getByRole("button", { name: "Answer" }));
    fireEvent.click(await screen.findByRole("button", { name: "Close conversation" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Close conversation" })).toBeNull());
  });
});
