import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";

import type { ConversationEntry, ConversationPage, SessionOut } from "@/lib/api";

import { ConversationDrawer, EntryView, TriggerChips, pendingCalls, questionsOf, messageSegments, segmentsLabel, slashCommand, toolSummary, visibleEntries } from "@/components/Conversation";
import { SessionsTable } from "@/components/SessionsTable";
import { requestBody, requestUrl } from "@/test-utils/fetch";
import { inApp } from "@/test-utils/render";

const SESSION: SessionOut = {
  id: 7,
  cli: "claude",
  external_id: "abc",
  project_dir: "/w/charles",
  title: "Fix login",
  model: "claude-opus-5-5",
  status: "idle",
  online: false,
  origin: "charles",
  started_at: null,
  last_event_at: "2026-11-17T11:30:00Z",
  turns: 2,
  requests: 3,
  tokens_in: 1,
  tokens_out: 2,
  cache_read: 0,
  cache_write: 0,
  context_tokens: 0,
  context_window: null,
  cost: 0,
  resume_command: null,
  controllable: false,
  activity: "offline",
  trigger: "automatic",
  source: "internal",
  schedule_id: null,
};

const entry = (over: Partial<ConversationEntry>): ConversationEntry => ({
  kind: "assistant",
  ts: "2026-11-17T11:00:00Z",
  text: "",
  tool: null,
  is_error: false,
  truncated: false,
  ...over,
});

const ENTRIES = [
  entry({ kind: "user", text: "Fix the login bug" }),
  entry({ kind: "thinking", text: "The token expires" }),
  entry({ kind: "tool_call", tool: "Read", text: '{"file":"auth.py"}' }),
  entry({ kind: "tool_result", tool: "Read", text: "def login(): ...", truncated: true }),
  entry({ kind: "tool_result", tool: "Bash", text: "exit 1", is_error: true }),
  entry({ kind: "assistant", text: "## Done\n\nFixed **expiry**." }),
  entry({ kind: "system", text: "compacted" }),
];

function mockPages(pages: ConversationPage[]) {
  const urls: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    urls.push(requestUrl(input));
    const page = pages[Math.min(urls.length - 1, pages.length - 1)];
    return new Response(JSON.stringify(page), { status: 200 });
  });
  return urls;
}

function wrap(node: ReactNode) {
  render(inApp(node));
}

const observers: MockObserver[] = [];
class MockObserver {
  callback: IntersectionObserverCallback;
  root: Element | Document | null;
  rootMargin: string;
  observe = vi.fn();
  disconnect = vi.fn();
  constructor(callback: IntersectionObserverCallback, options?: IntersectionObserverInit) {
    this.callback = callback;
    this.root = options?.root ?? null;
    this.rootMargin = options?.rootMargin ?? "";
    observers.push(this);
  }
  trigger(visible: boolean) {
    act(() => this.callback([{ isIntersecting: visible } as IntersectionObserverEntry], this as unknown as IntersectionObserver));
  }
}

beforeEach(() => vi.stubGlobal("IntersectionObserver", MockObserver));
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  observers.length = 0;
});

describe("Conversation", () => {
  it("labels trigger and source", () => {
    render(<TriggerChips session={{ trigger: "manual", source: "external" }} />);
    expect(screen.getByText("Manual")).toBeInTheDocument();
    expect(screen.getByText("charles run")).toBeInTheDocument();
  });

  it("summarizes tool calls and clips long text", () => {
    expect(toolSummary({ tool: "Bash", text: '{"command":"git status","description":"Show status"}' })).toEqual({
      title: "Show status",
      detail: "git status",
    });
    expect(toolSummary({ tool: "X", text: '{"n":1,"name":"alpha"}' }).title).toBe("alpha");
    expect(toolSummary({ tool: "exec_command", text: '{"cmd":"rg --files .","workdir":"/w"}' })).toEqual({
      title: "rg --files .",
      detail: "rg --files .",
    });
    expect(toolSummary({ tool: "X", text: "[1,2]" }).title).toBe("[1,2]");
    expect(toolSummary({ tool: "X", text: "not json\nmore" })).toEqual({ title: "not json", detail: "not json\nmore" });
    const long = Array.from({ length: 30 }, (_, i) => `line ${i}`).join("\n");
    render(<EntryView entry={entry({ kind: "user", text: long })} />);
    fireEvent.click(screen.getByRole("button", { name: "Show all (30 lines)" }));
    expect(screen.getByRole("button", { name: "Show less" })).toBeInTheDocument();
  });

  it("filters thinking, tools and search", () => {
    const opts = { thinking: false, tools: true, search: "" };
    expect(visibleEntries(ENTRIES, opts).map((e) => e.kind)).not.toContain("thinking");
    expect(visibleEntries(ENTRIES, { ...opts, tools: false }).map((e) => e.kind)).toEqual(["user", "assistant", "system"]);
    expect(visibleEntries(ENTRIES, { ...opts, thinking: true, search: "read auth" })).toHaveLength(1);
  });

  it("shows a recorded slash command as the command, not its markup", () => {
    expect(slashCommand("<command-name>/clear</command-name> <command-message>clear</command-message> <command-args></command-args>")).toBe("/clear");
    expect(slashCommand("<command-name>model</command-name><command-args>opus</command-args>")).toBe("/model opus");
    expect(slashCommand("plain question about <command-name>")).toBeNull();
    render(<EntryView entry={{ kind: "user", text: "<command-name>/clear</command-name><command-args></command-args>", ts: null } as ConversationEntry} />);
    expect(screen.getByText("/clear")).toBeInTheDocument();
    expect(screen.queryByText(/command-name/)).toBeNull();
  });

  it("splits what the CLI wraps into a user message from what you typed, and shows each as what it is", () => {
    const done = "<task-notification> <task-id>bdv337lg6</task-id> <output-file>/tmp/tasks/bdv337lg6.output</output-file> <status>completed</status> <summary>Background command \"Build\" completed (exit code 0)</summary> </task-notification>";
    const pasted = `<pasted_content id="3fa2">This session is being continued from a previous conversation that ran out of context.\n\n<system-reminder> <tools-used-before-summary>Bash</tools-used-before-summary> </system-reminder> Summary: done</pasted_content id="3fa2">`;
    expect(messageSegments(`${done}\n\nrender this in the UI`)).toEqual([
      { kind: "task", notification: { taskId: "bdv337lg6", status: "completed", summary: 'Background command "Build" completed (exit code 0)', outputFile: "/tmp/tasks/bdv337lg6.output" } },
      { kind: "text", text: "render this in the UI" },
    ]);
    expect(messageSegments(pasted)).toEqual([
      {
        kind: "pasted",
        text: expect.stringContaining("Summary: done") as string,
        segments: [
          { kind: "summary", text: "This session is being continued from a previous conversation that ran out of context." },
          { kind: "reminder", text: "<tools-used-before-summary>Bash</tools-used-before-summary>" },
          { kind: "text", text: "Summary: done" },
        ],
      },
    ]);
    expect(messageSegments("<bash-input>ls</bash-input><bash-stdout>a.txt</bash-stdout><bash-stderr></bash-stderr>")).toEqual([
      { kind: "shell", text: "ls" },
      { kind: "output", text: "a.txt", error: false },
    ]);
    expect(messageSegments("<local-command-caveat>Caveat: ignore</local-command-caveat><local-command-stderr>boom</local-command-stderr>")).toEqual([
      { kind: "output", text: "boom", error: true },
    ]);
    expect(segmentsLabel(messageSegments(done))).toBe("Background task");
    expect(segmentsLabel(messageSegments("<system-reminder>x</system-reminder>"))).toBe("System reminder");
    expect(segmentsLabel(messageSegments(pasted))).toBeUndefined(); // you pasted it
    expect(segmentsLabel([])).toBeUndefined();

    const { unmount } = render(<EntryView entry={entry({ kind: "user", text: `${done}\n\nrender this in the UI\n\n${pasted}` })} />);
    expect(screen.getByRole("alert")).toHaveTextContent('Background command "Build" completed (exit code 0)');
    expect(screen.getByText("/tmp/tasks/bdv337lg6.output")).toBeInTheDocument();
    expect(screen.getByText("render this in the UI")).toBeInTheDocument();
    expect(screen.getByLabelText("Pasted text")).toHaveTextContent("Summary: done");
    expect(screen.getByText("Summary of the earlier conversation")).toBeInTheDocument();
    expect(screen.getByText("System reminder")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/<\/?(task-notification|pasted_content|system-reminder)/);
    unmount();
    render(
      <>
        <EntryView entry={entry({ kind: "user", text: "<task-notification><status>killed</status></task-notification><task-notification></task-notification>" })} />
        <EntryView entry={entry({ kind: "user", text: "<bash-input>ls</bash-input><bash-stdout>a.txt</bash-stdout><bash-stderr>denied</bash-stderr>" })} />
        <EntryView entry={entry({ kind: "user", text: "   " })} />
      </>,
    );
    expect(screen.getByText("Background task killed")).toBeInTheDocument();
    expect(screen.getByText("Background task ended")).toBeInTheDocument();
    expect(screen.getByText("Shell command")).toBeInTheDocument();
    expect(screen.getByText("$ ls")).toBeInTheDocument();
    expect(screen.getByText("denied")).toBeInTheDocument();
  });

  it("renders every kind of entry", () => {
    render(
      <>
        {ENTRIES.map((e, i) => (
          <EntryView key={i} entry={e} />
        ))}
      </>,
    );
    expect(screen.getByText("Fix the login bug")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Done" })).toBeInTheDocument();
    expect(screen.getByText("Thinking")).toBeInTheDocument();
    expect(screen.getByText(/Result of Read/)).toBeInTheDocument();
    expect(screen.getByText(/Error from Bash/)).toBeInTheDocument();
    expect(screen.getByText("System")).toBeInTheDocument();
    expect(screen.getByText(/Truncated/)).toBeInTheDocument();
  });

  it("shows an edit as a diff, a write as its lines and a patch as its own diff", () => {
    render(
      inApp(
        <>
          <EntryView entry={entry({ kind: "tool_call", tool: "Edit", text: JSON.stringify({ file_path: "/w/a.py", old_string: "x\ny", new_string: "x\nz" }) })} />
          <EntryView entry={entry({ kind: "tool_call", tool: "Write", text: JSON.stringify({ file_path: "/w/one.md", content: "# Hi" }) })} />
          <EntryView entry={entry({ kind: "tool_call", tool: "write", text: JSON.stringify({ filePath: "/w/two.md", content: "a\nb" }) })} />
          <EntryView entry={entry({ kind: "tool_call", tool: "apply_patch", text: JSON.stringify({ patchText: "-a\n+b" }) })} />
        </>,
      ),
    );
    expect(screen.getByText(/\/w\/a\.py/)).toBeInTheDocument();
    expect(screen.getAllByLabelText("1 added, 1 removed")).toHaveLength(2);
    expect(screen.getAllByRole("row").map((r) => r.dataset.kind)).toEqual(["context", "del", "add", "del", "add"]);
    expect(screen.getByText(/\/w\/one\.md · 1 line$/)).toBeInTheDocument();
    expect(screen.getByText(/\/w\/two\.md · 2 lines$/)).toBeInTheDocument();
    expect(screen.getByText("# Hi")).toBeInTheDocument();
    expect(screen.getByText(/^Patch/)).toBeInTheDocument();
  });

  it("shows three entry-shaped placeholders while the first page loads, with static reduced-motion bars", async () => {
    let finish!: (page: ConversationPage) => void;
    vi.spyOn(globalThis, "fetch").mockImplementation(() => new Promise((resolve) => {
      finish = (page) => resolve(new Response(JSON.stringify(page)));
    }));
    wrap(<ConversationDrawer session={SESSION} onClose={() => {}} />);
    const log = screen.getByRole("log", { name: "Conversation" });
    const status = screen.getByRole("status", { name: "Loading the conversation" });
    const placeholders = within(status).getAllByTestId("entry-placeholder");
    expect(placeholders).toHaveLength(3);
    expect(placeholders.every((node) => node.getAttribute("aria-hidden") === "true")).toBe(true);
    expect(status.textContent).toBe(""); // no caption text
    expect(Array.from(document.styleSheets).flatMap((sheet) => Array.from(sheet.cssRules, (rule) => rule.cssText))
      .some((rule) => rule.includes("prefers-reduced-motion: reduce") && rule.includes("animation: none"))).toBe(true);
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    await act(async () => finish({ items: [entry({ text: "First" })], total: 1, available: true, reason: null }));
    expect(await screen.findByText("First")).toBeInTheDocument();
    expect(log.querySelectorAll('[data-testid="entry-placeholder"]')).toHaveLength(0);
    expect(screen.queryByRole("status", { name: "Loading the conversation" })).toBeNull();
  });

  it("renders the placeholders with reduced motion requested", () => {
    vi.stubGlobal("matchMedia", vi.fn().mockImplementation((query: string) => ({
      matches: query === "(prefers-reduced-motion: reduce)", media: query,
      addListener: vi.fn(), removeListener: vi.fn(), addEventListener: vi.fn(), removeEventListener: vi.fn(),
    })));
    vi.spyOn(globalThis, "fetch").mockImplementation(() => new Promise(() => {}));
    wrap(<ConversationDrawer session={SESSION} onClose={() => {}} />);
    expect(within(screen.getByRole("status", { name: "Loading the conversation" })).getAllByTestId("entry-placeholder")).toHaveLength(3);
  });

  it("loads the conversation page by page, with search and switches", async () => {
    const urls = mockPages([
      { items: ENTRIES.slice(0, 4), total: 7, available: true, reason: null },
      { items: ENTRIES.slice(4), total: 7, available: true, reason: null },
    ]);
    const onClose = vi.fn();
    wrap(<ConversationDrawer session={SESSION} onClose={onClose} />);
    expect(await screen.findByText("Fix the login bug")).toBeInTheDocument();
    expect(screen.getByText("Automatic")).toBeInTheDocument();
    expect(screen.queryByText("The token expires")).toBeNull(); // thinking and tools hidden by default
    expect(screen.queryByText(/Result of Read/)).toBeNull();
    expect(screen.getByText("1 of 4 (7 in all) entries")).toBeInTheDocument();
    screen.getByRole("log").scrollTo = vi.fn();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    observers.at(-1)!.trigger(true);
    expect(await screen.findByRole("heading", { name: "Done" })).toBeInTheDocument();
    expect(urls[1]).toContain("offset=4");
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();

    fireEvent.click(screen.getByRole("switch", { name: "Thinking" }));
    expect(screen.getByText("The token expires")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("switch", { name: "Tools" }));
    expect(screen.getByText(/Result of Read/)).toBeInTheDocument();
    expect(screen.getByText("auth.py")).toBeInTheDocument(); // a tool call shows what it is about, not raw JSON
    const log = screen.getByRole("log", { name: "Conversation" });
    log.scrollTo = vi.fn();
    expect(screen.queryByRole("button", { name: "Scroll to the last loaded message" })).toBeNull(); // at the end
    Object.defineProperty(log, "scrollHeight", { configurable: true, value: 2000 });
    Object.defineProperty(log, "clientHeight", { configurable: true, value: 500 });
    fireEvent.scroll(log);
    fireEvent.click(screen.getByRole("button", { name: "Scroll to the last loaded message" }));
    expect(log.scrollTo).toHaveBeenCalled();
    fireEvent.change(screen.getByRole("textbox", { name: "Search the conversation" }), { target: { value: "nothing-like-this" } });
    expect(screen.getByText("Nothing matches in the loaded part.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close conversation" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled()); // after it slides out
  });

  it("closes once the session is ended, not when the confirmation is cancelled", async () => {
    const calls: { url: string; method: string }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = requestUrl(input);
      calls.push({ url, method: init?.method ?? "GET" });
      if (url.endsWith("/close")) return new Response(null, { status: 204 });
      return new Response(JSON.stringify({ items: [], total: 0, available: true, reason: null }));
    });
    const onClose = vi.fn();
    wrap(<ConversationDrawer session={{ ...SESSION, controllable: true, activity: "online" }} onClose={onClose} />);
    fireEvent.click(screen.getByRole("button", { name: "End session" }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "End this session?" })).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "End this session?" })).toBeNull());
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "End session" }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "End this session?" })).getByRole("button", { name: "End session" }));
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce()); // after it slides out
    expect(calls.filter((c) => c.method === "POST").map((c) => c.url)).toEqual([expect.stringMatching(/\/api\/sessions\/7\/close$/)]);
  });

  it("fetches the next page at the sentinel, without duplicate requests while pending", async () => {
    let finish!: (page: ConversationPage) => void;
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      urls.push(requestUrl(input));
      if (urls.length === 1) return new Response(JSON.stringify({ items: [entry({ text: "First" })], total: 2, available: true, reason: null }));
      return new Promise((resolve) => { finish = (page) => resolve(new Response(JSON.stringify(page))); });
    });
    wrap(<ConversationDrawer session={SESSION} onClose={() => {}} />);
    expect(await screen.findByText("First")).toBeInTheDocument();
    expect(observers.at(-1)?.root).toBe(screen.getByRole("log"));
    expect(observers.at(-1)?.rootMargin).toBe("200px");
    expect(observers.at(-1)?.observe).toHaveBeenCalledWith(screen.getByTestId("conversation-sentinel"));
    observers.at(-1)!.trigger(true);
    await waitFor(() => expect(urls).toHaveLength(2));
    const status = screen.getByRole("status", { name: "Loading more messages" });
    expect(status.textContent).toBe("");
    expect(within(status).getAllByTestId("entry-placeholder")).toHaveLength(1);
    expect(screen.getByRole("log").lastElementChild).toBe(status.parentElement);
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    observers.at(-1)!.trigger(true);
    expect(urls).toHaveLength(2);
    expect(urls[1]).toContain("offset=1");
    await act(async () => finish({ items: [entry({ text: "Second" })], total: 2, available: true, reason: null }));
    expect(await screen.findByText("Second")).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "Loading more messages" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("polls online sessions even away from the tail, without adding empty pages, and stops on tab change and unmount", async () => {
    const urls: string[] = [];
    let tail = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      urls.push(requestUrl(input));
      const page = urls.length === 1
        ? { items: [entry({ text: "First" })], total: 1, available: true, reason: null }
        : ++tail === 2
          ? { items: [entry({ text: "Second" })], total: 2, available: true, reason: null }
          : { items: [], total: tail === 1 ? 1 : 2, available: true, reason: null };
      return new Response(JSON.stringify(page));
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const view = render(<QueryClientProvider client={client}><ConversationDrawer session={{ ...SESSION, activity: "online" }} onClose={() => {}} /></QueryClientProvider>);
    expect(await screen.findByText("First")).toBeInTheDocument();
    screen.getByRole("log").scrollTo = vi.fn();
    const observer = observers.at(-1)!;
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("tab", { name: "Conversation" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(urls[1]).toContain("offset=1");
    expect(client.getQueryData<{ pages: ConversationPage[] }>(["conversation", 7])?.pages).toHaveLength(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    await act(async () => { await vi.advanceTimersByTimeAsync(50); });
    expect(urls).toHaveLength(3);
    expect(screen.getByRole("tab", { name: "Conversation" })).toHaveAttribute("aria-selected", "true");
    expect(client.getQueryData<{ pages: ConversationPage[] }>(["conversation", 7])?.pages.map((p) => p.items.map((i) => i.text))).toEqual([["First"], ["Second"]]);
    expect(screen.getByText("Second")).toBeInTheDocument();
    expect(client.getQueryData<{ pages: ConversationPage[] }>(["conversation", 7])?.pages).toHaveLength(2);
    observer.trigger(false);
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(urls[3]).toContain("offset=2");
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    const beforeStop = urls.length;
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(urls).toHaveLength(beforeStop);
    expect(observer.disconnect).toHaveBeenCalled();
    view.unmount();
  });

  it("retries when the CLI transcript is not yet available", async () => {
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      urls.push(requestUrl(input));
      return new Response(JSON.stringify(urls.length === 1
        ? { items: [], total: 0, available: false, reason: "no transcript recorded" }
        : { items: [entry({ text: "Now available" })], total: 1, available: true, reason: null }));
    });
    vi.useFakeTimers();
    wrap(<ConversationDrawer session={{ ...SESSION, activity: "online" }} onClose={() => {}} />);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    expect(screen.getByText(/no transcript recorded/)).toBeInTheDocument();
    await act(async () => { await vi.advanceTimersByTimeAsync(5050); });
    expect(screen.getByText("Now available")).toBeInTheDocument();
    expect(urls).toHaveLength(2);
  });

  it.each(["claude", "pi", "opencode"] as const)("shows new %s transcript entries without scrolling to the end", async (cli) => {
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = requestUrl(input);
      urls.push(url);
      const isFirst = urls.length === 1;
      const items = cli === "opencode"
        ? [entry({ kind: "tool_call", text: "{}", tool: "bash" }), entry({ kind: "tool_result", text: isFirst ? "working" : "done", tool: "bash" })]
        : isFirst ? [entry({ text: "First" })] : [entry({ text: "New answer" })];
      return new Response(JSON.stringify({ items, total: cli === "opencode" || !isFirst ? 2 : 1, available: true, reason: null }));
    });
    wrap(<ConversationDrawer session={{ ...SESSION, cli, activity: "online" }} onClose={() => {}} />);
    expect(await screen.findByRole("log")).toBeInTheDocument();
    screen.getByRole("log").scrollTo = vi.fn();
    if (cli === "opencode") fireEvent.click(screen.getByRole("switch", { name: "Tools" }));
    else expect(await screen.findByText("First")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("tab", { name: "Conversation" }));
    observers.at(-1)!.trigger(false);
    await act(async () => { await vi.advanceTimersByTimeAsync(5050); });
    expect(urls[1]).toContain(cli === "opencode" ? "offset=0" : "offset=1");
    expect(screen.getAllByText(cli === "opencode" ? "done" : "New answer").length).toBeGreaterThan(0);
    if (cli === "opencode") expect(screen.queryByText("working")).toBeNull();
  });

  it("stops polling as soon as closing starts", async () => {
    const urls = mockPages([{ items: [], total: 0, available: true, reason: null }]);
    wrap(<ConversationDrawer session={{ ...SESSION, activity: "online" }} onClose={() => {}} />);
    expect(await screen.findByText("No messages yet.")).toBeInTheDocument();
    vi.useFakeTimers();
    const observer = observers.at(-1)!;
    observer.trigger(true);
    await act(async () => { await vi.advanceTimersByTimeAsync(50); });
    const beforeClose = urls.length;
    fireEvent.click(screen.getByRole("button", { name: "Close conversation" }));
    expect(observer.disconnect).toHaveBeenCalled();
    await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
    expect(urls).toHaveLength(beforeClose);
  });

  it("automatically fetches all remaining pages when IntersectionObserver is unavailable", async () => {
    vi.stubGlobal("IntersectionObserver", undefined);
    let finish!: (page: ConversationPage) => void;
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      urls.push(requestUrl(input));
      if (urls.length === 1) return new Response(JSON.stringify({ items: [entry({ text: "First" })], total: 3, available: true, reason: null }));
      if (urls.length === 2) return new Promise((resolve) => { finish = (page) => resolve(new Response(JSON.stringify(page))); });
      return new Response(JSON.stringify({ items: [entry({ text: "Third" })], total: 3, available: true, reason: null }));
    });
    wrap(<ConversationDrawer session={SESSION} onClose={() => {}} />);
    expect(await screen.findByText("First")).toBeInTheDocument();
    expect(await screen.findByRole("status", { name: "Loading more messages" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    await act(async () => finish({ items: [entry({ text: "Second" })], total: 3, available: true, reason: null }));
    expect(await screen.findByText("Third")).toBeInTheDocument();
    expect(screen.getByText("Second")).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "Loading more messages" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
    expect(urls).toHaveLength(3);
    expect(urls[1]).toContain("offset=1");
    expect(urls[2]).toContain("offset=2");
  });

  it("continues checking an offline tail and follows only when at the bottom", async () => {
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      urls.push(requestUrl(input));
      const items = urls.length === 1 ? [entry({ text: "First" })] :
        urls.length === 2 ? [entry({ text: "Second" })] : [entry({ text: "Third" })];
      return new Response(JSON.stringify({ items, total: urls.length, available: true, reason: null }));
    });
    const view = render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><ConversationDrawer session={SESSION} onClose={() => {}} /></QueryClientProvider>);
    expect(await screen.findByText("First")).toBeInTheDocument();
    const log = screen.getByRole("log");
    log.scrollTo = vi.fn();
    Object.defineProperties(log, { scrollHeight: { configurable: true, value: 1000 }, clientHeight: { configurable: true, value: 200 }, scrollTop: { configurable: true, writable: true, value: 800 } });
    const observer = observers.at(-1)!;
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("tab", { name: "Conversation" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    await act(async () => { await vi.advanceTimersByTimeAsync(50); });
    expect(urls).toHaveLength(2);
    expect(screen.getByText("Second")).toBeInTheDocument();
    expect(log.scrollTo).toHaveBeenCalledWith({ top: 1000 });
    expect(screen.queryByText("1 new")).toBeNull();
    log.scrollTop = 0;
    observer.trigger(false);
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(screen.getByText("Third")).toBeInTheDocument();
    expect(screen.getByText("1 new")).toBeInTheDocument();
    expect(log.scrollTo).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText("1 new"));
    expect(log.scrollTo).toHaveBeenCalledTimes(2);
    expect(screen.queryByText("1 new")).toBeNull();
    view.unmount();
    expect(observer.disconnect).toHaveBeenCalled();
  });

  it("shows the session details, usage and resume command in their own tab", async () => {
    mockPages([{ items: [], total: 0, available: true, reason: null }]);
    wrap(
      <ConversationDrawer
        session={{ ...SESSION, resume_command: "claude --resume abc", activity: "online" }}
        onClose={() => {}}
      />,
    );
    expect(screen.getByText("Online")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    expect(screen.getByText("Cache write")).toBeInTheDocument();
    expect(screen.getByText("abc")).toBeInTheDocument();
    expect(screen.getByText("claude --resume abc")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Search the conversation" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
  });

  it("shows how full the context is in the header and in the details, with or without a known window", async () => {
    mockPages([{ items: [], total: 0, available: true, reason: null }]);
    const { unmount } = render(inApp(<ConversationDrawer session={{ ...SESSION, context_tokens: 50_000, context_window: 200_000 }} onClose={() => {}} />));
    expect(screen.getByText("25% context")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    expect(screen.getByText("50,000 of 200,000")).toBeInTheDocument();
    unmount();
    render(inApp(<ConversationDrawer session={{ ...SESSION, context_tokens: 1_234 }} onClose={() => {}} />));
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    expect(screen.getByText("1,234")).toBeInTheDocument();
  });

  it("says when the transcript cannot be read, or is empty", async () => {
    mockPages([{ items: [], total: 0, available: false, reason: "transcript not found" }]);
    wrap(<ConversationDrawer session={{ ...SESSION, title: null, model: null }} onClose={() => {}} />);
    expect(await screen.findByText(/cannot be read: transcript not found/)).toBeInTheDocument();
    expect(screen.getByText("Untitled session")).toBeInTheDocument();
    vi.restoreAllMocks();
    mockPages([{ items: [], total: 0, available: true, reason: null }]);
    wrap(<ConversationDrawer session={{ ...SESSION, id: 8 }} onClose={() => {}} />);
    expect(await screen.findByText("No messages yet.")).toBeInTheDocument();
  });

  it("finds the calls of the last turn still without a result", () => {
    const calls = [
      entry({ kind: "tool_call", tool: "Bash", text: "{}" }),
      entry({ kind: "user", text: "go on" }),
      entry({ kind: "tool_call", tool: "Read", text: "{}" }),
      entry({ kind: "tool_call", tool: "Edit", text: '{"file_path":"a.py"}' }),
      entry({ kind: "tool_result", tool: "Read", text: "ok" }),
    ];
    expect(pendingCalls(calls).map((c) => c.tool)).toEqual(["Edit"]);
    expect(pendingCalls([...calls, entry({ kind: "tool_result", tool: "Edit", text: "ok" })])).toEqual([]);
    expect(pendingCalls([])).toEqual([]);
    // A result with no open call of its tool settles nothing.
    expect(pendingCalls([entry({ kind: "tool_result", tool: "Bash", text: "ok" }), entry({ kind: "tool_call", tool: "Read", text: "{}" })]).map((c) => c.tool)).toEqual(["Read"]);
  });

  it("reads the questions of a question tool, and nothing from other calls", () => {
    const text = JSON.stringify({
      questions: [
        { header: "Scope", question: "Which one?", multiSelect: true, options: [{ label: "A", description: "first" }, { label: "B" }, {}] },
        { question: "" },
      ],
    });
    expect(questionsOf({ text })).toEqual([
      { header: "Scope", question: "Which one?", multi: true, options: [{ label: "A", description: "first" }, { label: "B", description: null }] },
    ]);
    expect(questionsOf({ text: '{"command":"ls"}' })).toBeNull();
    expect(questionsOf({ text: "not json" })).toBeNull();
  });

  it("reads plain-string options, skips malformed questions, and accepts OpenCode's multiple flag", () => {
    const text = JSON.stringify({
      questions: [
        null,
        "not a question",
        { question: "Go on?", multiple: true, options: "yes or no" },
        { question: "Pick one", options: ["A", " ", null, { label: "B", description: 3 }] },
      ],
    });
    expect(questionsOf({ text })).toEqual([
      { header: null, question: "Go on?", multi: true, options: [] },
      { header: null, question: "Pick one", multi: false, options: [{ label: "A", description: null }, { label: "B", description: null }] },
    ]);
  });

  it("labels entries without a tool, a time or a known kind", () => {
    const { container } = render(
      <>
        <EntryView entry={entry({ kind: "tool_call", tool: null, text: "{}", ts: null })} />
        <EntryView entry={entry({ kind: "tool_result", tool: null, text: "ok", ts: null })} />
        {/* A kind newer than this console: shown as a system entry. */}
        <EntryView entry={entry({ kind: "compaction" as ConversationEntry["kind"], text: "squashed", ts: null })} />
      </>,
    );
    expect(screen.getByText("Tool")).toBeInTheDocument();
    expect(screen.getByText("Result of tool")).toBeInTheDocument();
    expect(screen.getByText("System")).toBeInTheDocument();
    expect(screen.getByText("squashed")).toBeInTheDocument();
    // No time to show: nothing that looks like a date.
    expect(container.textContent).not.toMatch(/\d{1,2}[/.]\d{1,2}/);
  });

  it("shows what the session changed in its own tab, and no such tab without a folder", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const body = requestUrl(input).includes("/changes")
        ? { available: true, reason: null, base: "head", files: [], truncated: false }
        : { items: [], total: 0, available: true, reason: null };
      return new Response(JSON.stringify(body), { status: 200 });
    });
    wrap(<ConversationDrawer session={SESSION} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("tab", { name: "Changes" }));
    expect(await screen.findByText("Nothing changed.")).toBeInTheDocument();
  });

  it("shows what a waiting session asks, with tools hidden, and nothing once answered", async () => {
    const ask = entry({
      kind: "tool_call",
      tool: "AskUserQuestion",
      text: JSON.stringify({ questions: [{ header: "Lib", question: "Which library?", options: [{ label: "Zod", description: "schemas" }, { label: "Yup" }] }] }),
    });
    mockPages([{ items: [entry({ kind: "user", text: "Pick" }), ask], total: 2, available: true, reason: null }]);
    wrap(<ConversationDrawer session={{ ...SESSION, status: "waiting", resume_command: "claude -r abc" }} onClose={() => {}} />);
    const card = within(await screen.findByRole("region", { name: "Waiting for your answer" }));
    expect(card.getByText("Which library?")).toBeInTheDocument();
    expect(card.getByText("Zod")).toBeInTheDocument();
    expect(card.getByText(": schemas")).toBeInTheDocument();
    expect(card.getByText("Yup")).toBeInTheDocument();
    expect(card.getByRole("button", { name: "Copy resume command" })).toBeInTheDocument();
  });

  it("shows the agent's task list in the footer, with tools hidden, and no footer without tasks or a terminal", async () => {
    const items = [
      entry({ kind: "user", text: "Plan it" }),
      entry({ kind: "tool_call", tool: "todowrite", text: JSON.stringify({ todos: [{ content: "Write tests", status: "completed" }, { content: "Ship", status: "in_progress" }] }) }),
    ];
    mockPages([{ items, total: 2, available: true, reason: null }]);
    wrap(<ConversationDrawer session={{ ...SESSION, cli: "opencode" }} onClose={() => {}} />);
    const tasks = within(await screen.findByRole("group", { name: "Tasks" }));
    expect(tasks.getByText("Tasks 1 of 2 done")).toBeInTheDocument();
    expect(tasks.getByText("· Ship")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Message" })).not.toBeInTheDocument();
  });

  it("keeps the composer alone in the footer when the agent keeps no task list", async () => {
    mockPages([{ items: [entry({ kind: "user", text: "Hi" })], total: 1, available: true, reason: null }]);
    wrap(<ConversationDrawer session={{ ...SESSION, controllable: true }} onClose={() => {}} />);
    expect(await screen.findByRole("textbox", { name: "Message" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Tasks" })).not.toBeInTheDocument();
  });

  it("shows the permission a waiting session asks for", async () => {
    const items = [entry({ kind: "user", text: "Run it" }), entry({ kind: "tool_call", tool: "Bash", text: '{"command":"rm -rf build"}' })];
    mockPages([{ items, total: 2, available: true, reason: null }]);
    wrap(<ConversationDrawer session={{ ...SESSION, status: "waiting" }} onClose={() => {}} />);
    const card = within(await screen.findByRole("region", { name: "Waiting for your answer" }));
    expect(card.getByText("Permission requested: Bash")).toBeInTheDocument();
    expect(card.getByText("rm -rf build")).toBeInTheDocument();
    expect(card.queryByRole("button", { name: "Copy resume command" })).not.toBeInTheDocument();
  });

  it("asks for an unnamed tool and says a question takes several answers", async () => {
    const ask = entry({
      kind: "tool_call",
      tool: "question",
      ts: null,
      text: JSON.stringify({ questions: [{ question: "Which files?", multiple: true, options: ["a.py", "b.py"] }] }),
    });
    const unnamed = entry({ kind: "tool_call", tool: null, ts: null, text: '{"command":"make"}' });
    mockPages([{ items: [entry({ kind: "user", text: "Go", ts: null }), ask, unnamed], total: 3, available: true, reason: null }]);
    wrap(<ConversationDrawer session={{ ...SESSION, status: "waiting" }} onClose={() => {}} />);
    const card = within(await screen.findByRole("region", { name: "Waiting for your answer" }));
    expect(card.getByText("Which files?")).toBeInTheDocument();
    expect(card.getByText("You can pick more than one.")).toBeInTheDocument();
    expect(card.getByText("a.py")).toBeInTheDocument();
    expect(card.getByText("Permission requested: a tool")).toBeInTheDocument();
    expect(card.getByText("make")).toBeInTheDocument();
    expect(screen.getByText("Go")).toBeInTheDocument();
  });

  it("counts a single turn with its cost, and shows an unknown project as a dash", async () => {
    mockPages([{ items: [], total: 0, available: true, reason: null }]);
    wrap(<ConversationDrawer session={{ ...SESSION, turns: 1, cost: 0.5, project_dir: null }} onClose={() => {}} />);
    expect(screen.queryByRole("tab", { name: "Changes" })).not.toBeInTheDocument();
    expect(screen.getByText("1 turn · $0.50")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    const project = screen.getByText("Project");
    expect(project.nextElementSibling).toHaveTextContent("-");
  });

  it("shows why the conversation could not be loaded", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: "Session not found" }), { status: 404 }));
    wrap(<ConversationDrawer session={SESSION} onClose={() => {}} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Session not found");
  });

  it("checks the tail one request at a time and skips a tail it cannot read", async () => {
    const urls: string[] = [];
    let finish!: (page: ConversationPage) => void;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      urls.push(requestUrl(input));
      if (urls.length === 1) return new Response(JSON.stringify({ items: [entry({ text: "First" })], total: 1, available: true, reason: null }));
      if (urls.length === 2) return new Promise((resolve) => { finish = (page) => resolve(new Response(JSON.stringify(page))); });
      return new Response(JSON.stringify({ items: [], total: 1, available: true, reason: null }));
    });
    wrap(<ConversationDrawer session={SESSION} onClose={() => {}} />);
    expect(await screen.findByText("First")).toBeInTheDocument();
    screen.getByRole("log").scrollTo = vi.fn();
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("tab", { name: "Conversation" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(urls).toHaveLength(2);
    // The first check is still waiting: the next tick does not send another.
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(urls).toHaveLength(2);
    await act(async () => finish({ items: [entry({ text: "Second" })], total: 2, available: false, reason: "rotated" }));
    expect(screen.queryByText("Second")).toBeNull();
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(urls).toHaveLength(3);
    expect(urls[2]).toContain("offset=1");
  });

  it("drops a tail that arrives after the conversation left the cache, and stops checking it", async () => {
    const urls: string[] = [];
    let finish!: (page: ConversationPage) => void;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      urls.push(requestUrl(input));
      if (urls.length === 1) return new Response(JSON.stringify({ items: [entry({ text: "First" })], total: 1, available: true, reason: null }));
      return new Promise((resolve) => { finish = (page) => resolve(new Response(JSON.stringify(page))); });
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><ConversationDrawer session={SESSION} onClose={() => {}} /></QueryClientProvider>);
    expect(await screen.findByText("First")).toBeInTheDocument();
    screen.getByRole("log").scrollTo = vi.fn();
    fireEvent.click(screen.getByRole("tab", { name: "Details" }));
    vi.useFakeTimers();
    fireEvent.click(screen.getByRole("tab", { name: "Conversation" }));
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(urls).toHaveLength(2);
    client.removeQueries({ queryKey: ["conversation", 7] });
    await act(async () => finish({ items: [entry({ text: "Second" })], total: 2, available: true, reason: null }));
    expect(client.getQueryData(["conversation", 7])).toBeUndefined();
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(urls).toHaveLength(2);
  });

  it("shows no card for a session that is not waiting", async () => {
    mockPages([{ items: [entry({ kind: "tool_call", tool: "Bash", text: "{}" })], total: 1, available: true, reason: null }]);
    wrap(<ConversationDrawer session={SESSION} onClose={() => {}} />);
    expect(await screen.findByText(/0 of 1/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Waiting for your answer" })).not.toBeInTheDocument();
  });

  it("opens a session from the table by click or Enter, not from its buttons", () => {
    const onOpen = vi.fn();
    render(<SessionsTable sessions={[{ ...SESSION, resume_command: "claude --resume abc" }]} items="sessions" empty="-" onOpen={onOpen} openId={7} />);
    const row = screen.getAllByRole("row")[1]!;
    expect(row).toHaveClass("Mui-selected");
    fireEvent.click(within(row).getByRole("button", { name: "Copy resume command" }));
    expect(onOpen).not.toHaveBeenCalled();
    fireEvent.click(within(row).getByText("Fix login"));
    fireEvent.keyDown(row, { key: "Enter" });
    expect(onOpen).toHaveBeenCalledTimes(2);
    expect(within(row).getByText("Internal")).toBeInTheDocument();
  });
});

describe("answering from the console", () => {
  afterEach(() => vi.restoreAllMocks());

  const ask = () =>
    entry({
      kind: "tool_call",
      tool: "AskUserQuestion",
      text: JSON.stringify({
        questions: [
          { question: "Which library?", options: [{ label: "Zod", description: "schemas" }, { label: "Yup" }] },
          { question: "Which version?", options: [{ label: "Latest" }] },
        ],
      }),
    });

  /** The conversation pages for GETs; every POST recorded and answered with ``post``. */
  function serve(items: ConversationEntry[], post: () => Response = () => new Response(null, { status: 204 })) {
    const posts: { url: string; body: unknown }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (init?.method === "POST") {
        posts.push({ url: requestUrl(input), body: requestBody(init) });
        return post();
      }
      return new Response(JSON.stringify({ items, total: items.length, available: true, reason: null }), { status: 200 });
    });
    return posts;
  }

  const live = { ...SESSION, cli: "claude", activity: "online" as const, status: "waiting", controllable: true };

  it("shows what the session asks from its screen, and picks an option with a click", async () => {
    const screen_ = {
      text: "Which color do you prefer?\n\u276f 1. Red\n     Pick red\n  2. Blue",
      options: [{ number: 1, label: "Red", detail: "Pick red" }, { number: 2, label: "Blue", detail: null }],
    };
    const posts: { url: string; body: unknown }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = requestUrl(input);
      if (init?.method === "POST") {
        posts.push({ url, body: requestBody(init) });
        return new Response(JSON.stringify({ detail: "Someone is typing in the session's terminal" }), { status: 409 });
      }
      if (url.endsWith("/screen")) return new Response(JSON.stringify(screen_), { status: 200 });
      return new Response(JSON.stringify({ items: [entry({ kind: "user", text: "Pick" }), ask()], total: 2, available: true, reason: null }), { status: 200 });
    });
    wrap(<ConversationDrawer session={live} onClose={() => {}} />);
    const card = within(await screen.findByRole("region", { name: "Waiting for your answer" }));
    expect(await card.findByLabelText("The session's terminal")).toHaveTextContent("Which color do you prefer?");
    fireEvent.click(card.getByRole("button", { name: "1. Red: Pick red" }));
    await waitFor(() => expect(posts).toEqual([{ url: "/api/sessions/7/input", body: { choice: 1 } }]));
    expect(await screen.findByText("Someone is typing in the session's terminal")).toBeInTheDocument();
    expect(card.getByRole("button", { name: "2. Blue" })).toBeInTheDocument();
    expect(card.queryByText("Which version?")).not.toBeInTheDocument(); // the transcript's card is for sessions outside Charles' terminal
  });

  it("refreshes the sessions once an option is picked", async () => {
    const screen_ = { text: "Pick one\n\u276f 1. Red\n  2. Blue", options: [{ number: 1, label: "Red", detail: null }, { number: 2, label: "Blue", detail: null }] };
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = requestUrl(input);
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (init?.method === "POST") return new Response(null, { status: 204 });
      if (url.endsWith("/screen")) return new Response(JSON.stringify(screen_), { status: 200 });
      return new Response(JSON.stringify({ items: [ask()], total: 1, available: true, reason: null }), { status: 200 });
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const invalidate = vi.spyOn(client, "invalidateQueries");
    render(<QueryClientProvider client={client}><ConversationDrawer session={live} onClose={() => {}} /></QueryClientProvider>);
    const card = within(await screen.findByRole("region", { name: "Waiting for your answer" }));
    fireEvent.click(await card.findByRole("button", { name: "2. Blue" }));
    await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ["sessions"] }));
    expect(calls).toContain("POST /api/sessions/7/input");
  });

  it("says why the screen cannot be read", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      requestUrl(input).endsWith("/screen")
        ? new Response(JSON.stringify({ detail: "The session is read-only" }), { status: 409 })
        : new Response(JSON.stringify({ items: [], total: 0, available: true, reason: null }), { status: 200 }),
    );
    wrap(<ConversationDrawer session={live} onClose={() => {}} />);
    expect(await screen.findByText("The session is read-only")).toBeInTheDocument();
  });

  it("sends a message, with the button or Cmd+Enter, and holds it while the agent works", async () => {
    const posts = serve([entry({ kind: "user", text: "Hi" })]);
    const { rerender } = render(
      <QueryClientProvider client={new QueryClient()}>
        <ConversationDrawer session={{ ...live, status: "idle" }} onClose={() => {}} />
      </QueryClientProvider>,
    );
    const box = await screen.findByRole("textbox", { name: "Message" });
    fireEvent.change(box, { target: { value: "carry on" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(posts).toEqual([{ url: "/api/sessions/7/input", body: { text: "carry on" } }]));
    await waitFor(() => expect(box).toHaveValue(""));
    fireEvent.change(box, { target: { value: "and test it" } });
    fireEvent.keyDown(box, { key: "Enter", metaKey: true });
    await waitFor(() => expect(posts).toHaveLength(2));
    fireEvent.keyDown(box, { key: "Enter" }); // a plain Enter is a new line
    expect(posts).toHaveLength(2);
    rerender(
      <QueryClientProvider client={new QueryClient()}>
        <ConversationDrawer session={{ ...live, status: "running" }} onClose={() => {}} />
      </QueryClientProvider>,
    );
    const working = await screen.findByRole("textbox", { name: "Message" });
    fireEvent.change(working, { target: { value: "wait" } });
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    fireEvent.keyDown(working, { key: "Enter", ctrlKey: true });
    expect(posts).toHaveLength(2);
  });

  it("ends the session after a confirmation", async () => {
    const posts = serve([]);
    wrap(<ConversationDrawer session={{ ...live, status: "idle" }} onClose={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "End session" }));
    const dialog = within(await screen.findByRole("dialog"));
    fireEvent.click(dialog.getByRole("button", { name: "End session" }));
    await waitFor(() => expect(posts).toEqual([{ url: "/api/sessions/7/close", body: undefined }]));
    await waitFor(() => expect(screen.queryByText(/Its CLI exits/)).not.toBeInTheDocument());
  });

  it("offers no controls for a running session outside Charles' terminal", async () => {
    serve([entry({ kind: "user", text: "Hi" })]);
    wrap(<ConversationDrawer session={{ ...live, controllable: false, status: "idle" }} onClose={() => {}} />);
    expect(await screen.findByText("Hi")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Message" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "End session" })).not.toBeInTheDocument();
  });
});
