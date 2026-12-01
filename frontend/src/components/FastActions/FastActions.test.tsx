import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { ItemOut, RunOut } from "@/lib/api";
import { presented } from "@/test-utils/items";

import { PrimaryAction, RowMenu, SecondaryButtons, StatusPicker } from "@/components/FastActions";
import { clearToasts } from "@/lib/toast";
import { mockFetch, requestUrl } from "@/test-utils/fetch";
import { inApp, testClient, wrap } from "@/test-utils/render";

const RUN: RunOut = {
  id: 9, cli: "claude", status: "queued", session_id: null, agent_id: null, prompt_id: null, prompt_version: null,
  created_at: "2026-11-17T10:00:00Z", finished_at: null, result: null,
};

const item = (over: Partial<ItemOut> = {}): ItemOut => presented({
  id: 4,
  source: "gitlab",
  kind: "review_requested",
  title: "feat: x",
  url: "https://gl/x",
  project: "g/app",
  state: "open",
  snooze_until: null,
  payload: { ref: "g/app!12" },
  first_seen_at: "2026-11-17T10:00:00Z",
  updated_at: "2026-11-17T10:00:00Z",
  run: null,
  actions: [],
  unread: false,
  ...over,
});

describe("PrimaryAction", () => {
  afterEach(() => vi.restoreAllMocks());

  it("approves only after confirmation", async () => {
    const calls = mockFetch();
    wrap(<SecondaryButtons item={item({ actions: ["approve"] })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    expect(screen.getByText(/Approve GitLab !12 "feat: x" as you\?/)).toBeInTheDocument();
    expect(calls).toHaveLength(0);
    fireEvent.click(screen.getAllByRole("button", { name: "Approve" }).at(-1)!);
    await waitFor(() => expect(calls[0]).toMatchObject({ url: "/api/inbox/4/actions/approve", method: "POST" }));
  });

  it("offers Approve once the agent's review found nothing on the current head, and says so", async () => {
    const calls = mockFetch();
    const onStartSession = vi.fn();
    wrap(<PrimaryAction item={item({ actions: ["approve"], review_clean: true })} onStartSession={onStartSession} />);
    const approve = screen.getByRole("button", { name: "Approve" });
    expect(approve).toHaveAccessibleDescription("The agent's review found nothing to report on the current head");
    fireEvent.click(approve);
    expect(screen.getByText(/nothing to report on its current head\. Approve GitLab !12 "feat: x" as you\?/)).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Approve" }).at(-1)!);
    await waitFor(() => expect(calls[0]).toMatchObject({ url: "/api/inbox/4/actions/approve", method: "POST" }));
    expect(onStartSession).not.toHaveBeenCalled();
  });

  it("can cancel a merge and shows errors", async () => {
    const calls = mockFetch(() => new Response(JSON.stringify({ detail: "glab: 405 not mergeable" }), { status: 502 }));
    wrap(<PrimaryAction item={item({ kind: "ready_to_merge", actions: ["merge"] })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Merge" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Merge" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Merge" }).at(-1)!);
    expect(await screen.findByText("glab: 405 not mergeable")).toBeInTheDocument();
  });

  it("changes a Notion status from the database options", async () => {
    const calls = mockFetch((url) => (url === "/api/inbox/4/statuses" ? ["Not started", "In progress", "Done"] : {}));
    wrap(<StatusPicker item={item({ source: "notion_tasks", kind: "notion_task", payload: { ref: "p1", status: "In progress" }, actions: ["set_status"] })} />);
    fireEvent.click(screen.getByRole("button", { name: "In progress" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Done" }));
    expect(screen.getByText(/from In progress to Done in Notion/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Change status" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")?.body).toEqual({ status: "Done" }));
  });

  it("shows a loading status menu before options arrive", () => {
    mockFetch(() => new Promise(() => {}));
    wrap(<StatusPicker item={item({ source: "notion_tasks", kind: "notion_task", payload: { ref: "p1" }, actions: ["set_status"] })} />);
    fireEvent.click(screen.getByRole("button", { name: "No status" }));
    expect(screen.getByText("Loading statuses…")).toBeInTheDocument();
  });

  it("replies to a Notion comment", async () => {
    const calls = mockFetch();
    wrap(<PrimaryAction item={item({ source: "notion_docs", kind: "notion_comment", payload: { ref: "d1" }, actions: ["reply"] })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    expect(screen.getByRole("button", { name: "Send reply" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Your reply"), { target: { value: "Done, see the PR" } });
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    await waitFor(() => expect(calls[0]).toMatchObject({ url: "/api/inbox/4/actions/reply", body: { text: "Done, see the PR" } }));
  });

  it("shows the whole thread, asks an agent for a draft and prefills the reply with it", async () => {
    const long = `Should similar events be stored? ${"x".repeat(300)}`;
    const thread = [
      { author: "Ana", at: "2026-11-17T10:00:00Z", text: long },
      { author: null, at: null, text: "" },
      "not a comment",
    ];
    const comment = (payload: Record<string, unknown>, over: Partial<ItemOut> = {}) =>
      item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"], payload: { ref: "d1", page: "15. Similar events", thread, ...payload }, ...over });
    const calls = mockFetch();
    const client = testClient();
    const view = wrap(<PrimaryAction item={comment({})} onStartSession={vi.fn()} />, client);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    const dialog = within(screen.getByRole("dialog", { name: "Reply on Notion" }));
    expect(dialog.getByText(long)).toBeInTheDocument(); // in full, not cut
    expect(dialog.getByText("(no text)")).toBeInTheDocument();
    expect(dialog.getByText("Someone")).toBeInTheDocument();
    fireEvent.click(dialog.getByRole("button", { name: "Draft with agent" }));
    await waitFor(() => expect(calls[0]).toMatchObject({ url: "/api/inbox/4/draft", method: "POST" }));
    // The run works: the button waits, the dialog says so.
    view.rerender(inApp(<PrimaryAction item={comment({}, { run: { ...RUN, status: "running" } })} onStartSession={vi.fn()} />, client));
    expect(screen.getByRole("status", { name: "Drafting" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Draft with agent" })).toBeDisabled();
    // The draft lands while the box is untouched: it fills in.
    view.rerender(
      inApp(<PrimaryAction item={comment({ draft: { text: "Stored, with the ids." } }, { run: { ...RUN, status: "done" } })} onStartSession={vi.fn()} />, client),
    );
    expect(screen.getByLabelText("Your reply")).toHaveValue("Stored, with the ids.");
    fireEvent.change(screen.getByLabelText("Your reply"), { target: { value: "Mine instead" } });
    fireEvent.click(screen.getByRole("button", { name: "Use the agent's draft" }));
    expect(screen.getByLabelText("Your reply")).toHaveValue("Stored, with the ids.");
    expect(screen.getByRole("button", { name: "Draft again" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    await waitFor(() => expect(calls.at(-1)).toMatchObject({ url: "/api/inbox/4/actions/reply", body: { text: "Stored, with the ids." } }));
  });

  it("chats with the agent about the draft, and sends your edits along", async () => {
    const chat = [
      { role: "user", text: "Agree, ask about staleness." }, // no time: just who
      { role: "agent", text: "Store them.\nStale?", at: "2026-11-17T10:01:00Z" },
    ];
    const comment = (over: Partial<ItemOut> = {}) =>
      item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"], payload: { ref: "d1", draft: { text: "Store them.\nStale?", messages: chat } }, ...over });
    const calls = mockFetch();
    const client = testClient();
    const view = wrap(<PrimaryAction item={comment()} onStartSession={vi.fn()} />, client);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    const log = within(screen.getByRole("log", { name: "Chat with the agent" }));
    expect(log.getByText("Agree, ask about staleness.")).toBeInTheDocument();
    expect(log.getByText(/Store them\.\s+Stale\?/)).toBeInTheDocument();
    expect(log.getByText(/^You/)).toBeInTheDocument();
    expect(log.getByText(/^Agent/)).toBeInTheDocument();
    // Edit the draft, then ask for a change: the feedback and your edits go to the agent.
    fireEvent.change(screen.getByLabelText("Your reply"), { target: { value: "Store them, with scores." } });
    fireEvent.change(screen.getByLabelText("Feedback on the draft"), { target: { value: "  Shorter.  " } });
    fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    await waitFor(() =>
      expect(calls[0]).toMatchObject({ url: "/api/inbox/4/draft", method: "POST", body: { feedback: "Shorter.", current: "Store them, with scores." } }),
    );
    await waitFor(() => expect(screen.getByLabelText("Feedback on the draft")).toHaveValue(""));
    expect(screen.getByLabelText("Your reply")).toHaveValue("Store them.\nStale?"); // the next draft fills it in
    // While the agent works, the feedback box waits.
    view.rerender(inApp(<PrimaryAction item={comment({ run: { ...RUN, status: "running" } })} onStartSession={vi.fn()} />, client));
    expect(screen.getByLabelText("Feedback on the draft")).toBeDisabled();
    // Nothing edited and no feedback: it just drafts again.
    view.rerender(inApp(<PrimaryAction item={comment({ run: { ...RUN, status: "done" } })} onStartSession={vi.fn()} />, client));
    fireEvent.click(screen.getByRole("button", { name: "Draft again" }));
    await waitFor(() => expect(calls.at(-1)).toMatchObject({ url: "/api/inbox/4/draft", body: {} }));
  });

  it("takes instructions before the first draft", async () => {
    const calls = mockFetch();
    wrap(<PrimaryAction item={item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"], payload: { ref: "d1" } })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    expect(screen.queryByRole("log")).toBeNull();
    fireEvent.change(screen.getByLabelText("Instructions for the agent (optional)"), { target: { value: "In Italian" } });
    fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    await waitFor(() => expect(calls[0]).toMatchObject({ url: "/api/inbox/4/draft", body: { feedback: "In Italian" } }));
  });

  it("falls back to the title without a thread, and ignores a blank draft", () => {
    mockFetch();
    wrap(<PrimaryAction item={item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"], title: "Spec: why?", payload: { ref: "d1", thread: "?", draft: { text: " " } } })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    const dialog = within(screen.getByRole("dialog", { name: "Reply on Notion" }));
    expect(dialog.getAllByText("Spec: why?")).toHaveLength(2); // as the heading and in place of the thread
    expect(dialog.getByLabelText("Your reply")).toHaveValue("");
    expect(dialog.getByRole("button", { name: "Draft with agent" })).toBeEnabled();
    expect(dialog.queryByRole("note")).toBeNull(); // no run yet
  });

  it("says when the agent's run ended without a draft", () => {
    mockFetch();
    const ended = (result: string | null) =>
      item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"], payload: { ref: "d1" }, run: { ...RUN, status: "done", finished_at: "2026-11-17T10:05:00Z", result } });
    const first = wrap(<PrimaryAction item={ended("I could not open the page.")} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    expect(screen.getByRole("note")).toHaveTextContent("The agent's last run ended without a draft: I could not open the page.");
    first.unmount();
    wrap(<PrimaryAction item={ended(null)} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    expect(screen.getByRole("note")).toHaveTextContent("The agent's last run ended without a draft.");
  });

  it("shows a long result only in the run's session, never cut mid-word", () => {
    mockFetch();
    const report = `${"x".repeat(400)} I didn't check open merge requests.`;
    wrap(<PrimaryAction item={item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"], payload: { ref: "d1" }, run: { ...RUN, status: "done", session_id: 7, finished_at: "2026-11-17T10:05:00Z", result: report } })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    expect(screen.getByRole("note")).toHaveTextContent("The agent's last run ended without a draft. See its session");
    expect(screen.getByRole("link", { name: "See its session" })).toHaveAttribute("href", "/sessions?session=7");
  });

  it("says the thread moved past the last draft rather than that the run drafted nothing", () => {
    mockFetch();
    const thread = [
      { author: "Ana", at: "2026-11-17T09:00:00Z", text: "stored?" },
      { author: "Ana", at: "2026-11-18T09:00:00Z", text: "only resolved ones" },
      { author: "Bob", at: "2026-11-18T10:00:00Z", text: "agreed" },
    ];
    wrap(<PrimaryAction item={item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"], payload: { ref: "d1", thread }, run: { ...RUN, status: "done", finished_at: "2026-11-17T10:05:00Z", result: "draft saved" } })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    expect(screen.getByRole("note")).toHaveTextContent("2 new comments since the agent's last draft: draft again to answer them.");
    expect(screen.queryByText(/ended without a draft/)).toBeNull();
    expect(screen.queryByText(/Ask the agent for a draft/)).toBeNull();
  });

  it("names a single new comment as one", () => {
    mockFetch();
    const thread = [{ author: "Ana", at: "2026-11-18T09:00:00Z", text: "only resolved ones" }];
    wrap(<PrimaryAction item={item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"], payload: { ref: "d1", thread }, run: { ...RUN, status: "done", finished_at: "2026-11-17T10:05:00Z" } })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    expect(screen.getByRole("note")).toHaveTextContent("A new comment since the agent's last draft: draft again to answer it.");
  });

  it("rebases and retries a pipeline with their own confirmations; waits on a dependency update in CI", async () => {
    const calls = mockFetch();
    const bot = (actions: ItemOut["actions"], payload = {}) =>
      item({ actions, payload: { ref: "g/app!12", bot: true, target_branch: "main", ...payload } });
    const { unmount } = wrap(<PrimaryAction item={bot(["approve", "rebase"])} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Rebase" }));
    expect(screen.getByText(/onto main\?/)).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Rebase" }).at(-1)!);
    await waitFor(() => expect(calls[0]).toMatchObject({ url: "/api/inbox/4/actions/rebase", method: "POST" }));
    // GitLab rebases afterwards: the toast says it was asked for, not that it is done.
    expect(await screen.findByText("Rebase requested on GitLab !12")).toBeInTheDocument();
    unmount();
    clearToasts();
    const second = wrap(<PrimaryAction item={bot(["approve", "retry_pipeline"])} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Retry pipeline" }));
    expect(screen.getByText(/Retry the failed jobs/)).toBeInTheDocument();
    second.unmount();
    const { container } = wrap(<PrimaryAction item={bot(["approve"], { ci: "running" })} onStartSession={vi.fn()} />);
    expect(container).toBeEmptyDOMElement(); // nothing to do until CI ends
    wrap(<PrimaryAction item={bot(["approve", "merge"])} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Merge" }));
    expect(screen.getByText(/Approve \(if your approval is still needed\) and merge/)).toBeInTheDocument();
  });

  it("asks Renovate to recreate a conflicting update, then waits for it", async () => {
    const calls = mockFetch();
    const renovate = (payload: Record<string, unknown>, actions: ItemOut["actions"]) =>
      item({ actions, payload: { ref: "g/app!12", bot: true, target_branch: "main", conflicts: true, ...payload } });
    const { unmount } = wrap(<PrimaryAction item={renovate({ renovate_rebase: "unticked" }, ["approve", "recreate"])} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Ask Renovate to rebase" }));
    expect(screen.getByText(/It conflicts with main\. Tick Renovate's rebase checkbox/)).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Ask Renovate to rebase" }));
    await waitFor(() => expect(calls[0]).toMatchObject({ url: "/api/inbox/4/actions/recreate", method: "POST" }));
    expect(await screen.findByText("Renovate asked to recreate GitLab !12")).toBeInTheDocument();
    unmount();
    clearToasts();
    wrap(<PrimaryAction item={renovate({ renovate_rebase: "ticked" }, ["approve"])} onStartSession={vi.fn()} />);
    expect(screen.getByText("Waiting for Renovate")).toBeInTheDocument();
  });

  it("shows nothing for a conflicting update that is not Renovate's", () => {
    mockFetch();
    const { container } = wrap(
      <PrimaryAction item={item({ actions: ["approve"], payload: { ref: "g/app!12", bot: true, conflicts: true } })} onStartSession={vi.fn()} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("shows a working session, and once it ended lets you start another", () => {
    mockFetch();
    const run = { id: 1, cli: "claude", session_id: 9, agent_id: null, prompt_id: null, prompt_version: null, created_at: "", finished_at: null, result: null };
    const onStartSession = vi.fn();
    const { unmount } = wrap(<PrimaryAction item={item({ kind: "issue_assigned", run: { ...run, status: "running" } })} onStartSession={onStartSession} />);
    expect(screen.getByText("Session working")).toBeInTheDocument();
    unmount();
    const second = wrap(<PrimaryAction item={item({ kind: "issue_assigned", run: { ...run, status: "done" } })} onStartSession={onStartSession} />);
    fireEvent.click(screen.getByRole("button", { name: "Work on it" })); // the same action as before, whatever the last session did
    second.unmount();
    wrap(<PrimaryAction item={item({ run: { ...run, status: "failed" } })} onStartSession={onStartSession} />);
    expect(screen.getByRole("button", { name: "Review" })).toBeInTheDocument();
    expect(onStartSession).toHaveBeenCalled();
  });

  it("can cancel a reply, or close it with Escape", async () => {
    const calls = mockFetch();
    wrap(<PrimaryAction item={item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"] })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    fireEvent.keyDown(screen.getByRole("dialog", { name: "Reply on Notion" }), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls).toHaveLength(0);
  });

  it("keeps clicks and keys on its controls and dialogs from reaching the row", () => {
    mockFetch();
    const onRowKey = vi.fn();
    const onRowClick = vi.fn();
    wrap(
      <div onKeyDown={onRowKey} onClick={onRowClick}>
        <PrimaryAction item={item({ kind: "ready_to_merge", actions: ["merge"] })} onStartSession={vi.fn()} />
      </div>,
    );
    fireEvent.keyDown(screen.getByRole("button", { name: "Merge" }), { key: "x" });
    fireEvent.click(screen.getByRole("button", { name: "Merge" }));
    // Typed in the dialog, which renders elsewhere in the page but bubbles through the component.
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "a" });
    expect(onRowKey).not.toHaveBeenCalled();
    expect(onRowClick).not.toHaveBeenCalled();
  });
});

describe("StatusPicker", () => {
  afterEach(() => vi.restoreAllMocks());

  const task = (status?: string) =>
    item({ source: "notion_tasks", kind: "notion_task", payload: { ref: "p1", ...(status ? { status } : {}) }, actions: ["set_status"] });
  const statusApi = () => mockFetch((url) => (url === "/api/inbox/4/statuses" ? ["Not started", "Done"] : {}));

  it("moves a task without a status", async () => {
    const calls = statusApi();
    wrap(<StatusPicker item={task()} />);
    fireEvent.click(screen.getByRole("button", { name: "No status" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Done" }));
    expect(screen.getByText('Move "feat: x" from its status to Done in Notion?')).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Change status" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST")).toMatchObject({ url: "/api/inbox/4/actions/set_status", body: { status: "Done" } }));
  });

  it("closes the status menu with Escape, and keeps keys from the row", async () => {
    const calls = statusApi();
    const onRowKey = vi.fn();
    wrap(
      <div onKeyDown={onRowKey}>
        <StatusPicker item={task("Not started")} />
      </div>,
    );
    fireEvent.keyDown(screen.getByRole("button", { name: "Not started" }), { key: "x" });
    expect(onRowKey).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Not started" }));
    expect(await screen.findByRole("menuitem", { name: "Done" })).toBeInTheDocument();
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("menu")).toBeNull());
    expect(calls.filter((c) => c.method === "POST")).toHaveLength(0);
  });

  it("is not shown on an item whose status cannot be changed", () => {
    mockFetch();
    const { container } = wrap(<StatusPicker item={item()} />);
    expect(container).toBeEmptyDOMElement();
  });
});

/** Stubs fetch with responses you release by hand: ``release(response)`` answers the oldest open call. */
function heldFetch(answer: (url: string) => Response | null = () => null) {
  const waiting: ((r: Response) => void)[] = [];
  const urls: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
    const url = requestUrl(input);
    urls.push(url);
    const now = answer(url);
    return now ? Promise.resolve(now) : new Promise<Response>((resolve) => waiting.push(resolve));
  });
  return { urls, release: (r: Response = new Response("{}")) => waiting.shift()!(r) };
}

describe("a running write", () => {
  afterEach(() => vi.restoreAllMocks());

  const bot = (over: Partial<ItemOut> = {}) =>
    item({ actions: ["approve", "rebase"], payload: { ref: "g/app!12", bot: true, target_branch: "main" }, ...over });

  it("spins on the dialog's button, which stays until the provider answers, then says so in a toast", async () => {
    const fetch = heldFetch();
    wrap(<PrimaryAction item={bot()} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Rebase" }));
    const dialog = screen.getByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Rebase" }));
    await waitFor(() => expect(fetch.urls).toEqual(["/api/inbox/4/actions/rebase"]));
    expect(within(dialog).getByRole("button", { name: "Rebase" })).toBeDisabled();
    expect(within(dialog).getByRole("progressbar")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Cancel" })).toBeDisabled();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(screen.getByRole("dialog")).toBeInTheDocument(); // the write runs: the dialog waits for it
    fetch.release();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByRole("alert")).toHaveTextContent("Rebase requested on GitLab !12");
  });

  it("keeps the dialog open on a failure, with the error in a toast, so you can try again", async () => {
    const calls = mockFetch(() => new Response(JSON.stringify({ detail: "glab: 405 not mergeable" }), { status: 502 }));
    wrap(<PrimaryAction item={item({ kind: "ready_to_merge", actions: ["merge"] })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Merge" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Merge" }));
    // Over the dialog (which hides the rest of the page from screen readers): found by its text.
    expect(await screen.findByText("glab: 405 not mergeable")).toBeInTheDocument();
    expect(within(screen.getByRole("dialog")).getByRole("button", { name: "Merge" })).toBeEnabled();
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Merge" }));
    await waitFor(() => expect(calls).toHaveLength(2));
  });

  it("keeps a failed reply with what you typed, and sends it once it works", async () => {
    let fail = true;
    mockFetch(() => (fail ? new Response(JSON.stringify({ detail: "ntn: page is locked" }), { status: 502 }) : {}));
    wrap(<PrimaryAction item={item({ source: "notion_docs", kind: "notion_comment", actions: ["reply"] })} onStartSession={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reply" }));
    fireEvent.change(screen.getByLabelText("Your reply"), { target: { value: "On it" } });
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    expect(await screen.findByText("ntn: page is locked")).toBeInTheDocument();
    expect(screen.getByLabelText("Your reply")).toHaveValue("On it");
    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Send reply" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(await screen.findByText("Reply sent")).toBeInTheDocument();
  });

  it("says where a task moved once its status changed", async () => {
    mockFetch((url) => (url.endsWith("/statuses") ? ["Todo", "Done"] : {}));
    wrap(<StatusPicker item={item({ source: "notion_tasks", kind: "notion_task", payload: { ref: "p1", status: "Todo" }, actions: ["set_status"] })} />);
    fireEvent.click(screen.getByRole("button", { name: "Todo" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: "Done" }));
    fireEvent.click(screen.getByRole("button", { name: "Change status" }));
    expect(await screen.findByText("Moved to Done")).toBeInTheDocument();
  });
});

describe("RowMenu", () => {
  afterEach(() => vi.restoreAllMocks());

  const handlers = () => ({ onStartSession: vi.fn(), onSnooze: vi.fn(), onDone: vi.fn(), onToggleRead: vi.fn() });

  it("links an unknown source and the pipeline, and confirms its other actions", async () => {
    const calls = mockFetch();
    const onRowKey = vi.fn();
    const mr = item({ source: "jira", actions: ["approve"], payload: { pipeline_url: "https://ci/p/1" } });
    wrap(
      <div onKeyDown={onRowKey}>
        <RowMenu item={mr} {...handlers()} />
      </div>,
    );
    fireEvent.keyDown(screen.getByRole("button", { name: "More actions" }), { key: "x" });
    expect(onRowKey).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "More actions" }));
    expect(await screen.findByRole("menuitem", { name: "Open in jira" })).toHaveAttribute("href", "https://gl/x");
    expect(screen.getByRole("menuitem", { name: "Open pipeline" })).toHaveAttribute("href", "https://ci/p/1");
    fireEvent.click(screen.getByRole("menuitem", { name: "Approve…" }));
    // No reference to name: just the source and the title.
    expect(screen.getByText('Approve jira "feat: x" as you?')).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(calls[0]).toMatchObject({ url: "/api/inbox/4/actions/approve", method: "POST" }));
  });

  it("snoozes once from the menu's button, even when Snooze is clicked again as the menu closes", async () => {
    mockFetch();
    const h = handlers();
    const mr = item();
    wrap(<RowMenu item={mr} {...h} />);
    const button = screen.getByRole("button", { name: "More actions" });
    fireEvent.click(button);
    const snooze = await screen.findByRole("menuitem", { name: "Snooze…" });
    fireEvent.click(snooze);
    fireEvent.click(snooze);
    expect(h.onSnooze).toHaveBeenCalledOnce();
    expect(h.onSnooze).toHaveBeenCalledWith(mr, button);
  });
});
