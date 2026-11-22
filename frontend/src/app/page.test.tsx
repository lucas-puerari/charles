import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import type { InboxOut, ItemOut, ProposalOut, ProviderCategory, RunIn, SessionOut } from "@/lib/api";
import { mockFetch } from "@/test-utils/fetch";
import { checksItem, PROMPTS } from "@/test-utils/items";
import { proposal } from "@/test-utils/proposals";
import { provider } from "@/test-utils/providers";
import { session } from "@/test-utils/sessions";

import HomePage from "./page";

// The page arranges these; each has its own tests. The stubs show what the page hands them and
// expose the callbacks it passes, so these tests check the page's own wiring.
vi.mock("@/components/ProviderStrip", () => ({ ProviderStrip: () => null }));
vi.mock("@/components/SessionStrip", () => ({
  SessionStrip: ({ sessions }: { sessions: SessionOut[] }) => (
    <section aria-label="Session strip">{sessions.map((s) => s.title).join(", ")}</section>
  ),
}));
vi.mock("@/components/YourCall", () => ({
  YourCall: (props: { proposals: ProposalOut[]; sessions: SessionOut[]; items: ItemOut[]; onOpenItem: (item: ItemOut) => void }) => (
    <section aria-label="Your call">
      <p>{`${props.proposals.length} proposals, ${props.sessions.length} sessions, items ${props.items.map((i) => i.id).join(" ")}`}</p>
      {props.items.map((item) => (
        <button key={item.id} type="button" onClick={() => props.onOpenItem(item)}>{`Open ${item.id}`}</button>
      ))}
    </section>
  ),
}));
vi.mock("@/components/InboxList", () => ({
  InboxList: (props: { items: ItemOut[]; snoozed: ItemOut[]; onStartSession: (item: ItemOut) => void; focus: { id: number } | null }) => (
    <div aria-label="Inbox list" role="list">
      <p>{`open ${props.items.map((i) => i.id).join(" ")}; snoozed ${props.snoozed.map((i) => i.id).join(" ")}; focus ${props.focus?.id ?? "none"}`}</p>
      {props.items.map((item) => (
        <button key={item.id} type="button" onClick={() => props.onStartSession(item)}>{`Start ${item.id}`}</button>
      ))}
    </div>
  ),
}));
vi.mock("@/components/StartSessionDialog", () => ({
  StartSessionDialog: (props: { initial: RunIn | null; item?: ItemOut; onClose: () => void }) =>
    props.initial && (
      <div role="dialog" aria-label="Start a session">
        <p>{props.initial.title}</p>
        <pre>{props.initial.prompt}</pre>
        <p>{`in ${props.initial.project_dir || "(no folder)"} for item ${props.item?.id}`}</p>
        <button type="button" onClick={props.onClose}>Cancel</button>
      </div>
    ),
}));

const WORKSPACE = { folders: ["/w"], repos: [{ path: "/w/v2", name: "v2", remote: "o/v2", worktree: false }] };
const ACTIVE: ProviderCategory[] = [{ key: "tasks", label: "Tasks", providers: [provider()] }];
const EMPTY: InboxOut = { items: [], snoozed: [], sessions: [] };
const failed = (detail: string) => new Response(JSON.stringify({ detail }), { status: 500 });

interface Api {
  inbox?: InboxOut | Response;
  proposals?: ProposalOut[] | Response;
  providers?: ProviderCategory[] | Response;
  workspace?: unknown;
  prompts?: unknown;
}

function renderHome({ inbox = EMPTY, proposals = [], providers = ACTIVE, workspace = WORKSPACE, prompts = PROMPTS }: Api = {}) {
  const routes: Record<string, unknown> = {
    "/api/inbox": inbox,
    "/api/proposals": proposals,
    "/api/providers": providers,
    "/api/workspace": workspace,
    "/api/prompts": prompts,
  };
  mockFetch((url) => routes[url]);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <HomePage />
    </QueryClientProvider>,
  );
  /** Resolves once every query of the page has an answer, data or error. */
  const settled = () =>
    waitFor(() => {
      for (const key of Object.keys(routes)) expect(client.getQueryState([key.slice(5)])?.status).not.toBe("pending");
    });
  return { settled };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Home page", () => {
  it("says all is clear when nothing waits and a provider is on", async () => {
    const { settled } = renderHome();
    expect(await screen.findByText(/^All clear: no session is waiting/)).toBeInTheDocument();
    await settled();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("region", { name: "Session strip" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Work" })).toBeNull();
    // Your call still renders, with nothing to decide.
    expect(screen.getByRole("region", { name: "Your call" })).toHaveTextContent("0 proposals, 0 sessions, items");
  });

  it.each<[string, Api]>([
    ["a proposal", { proposals: [proposal()] }],
    ["a session", { inbox: { ...EMPTY, sessions: [session()] } }],
    ["an open item", { inbox: { ...EMPTY, items: [checksItem()] } }],
    ["a snoozed item", { inbox: { ...EMPTY, snoozed: [checksItem()] } }],
  ])("does not say all is clear with %s", async (_what, api) => {
    const { settled } = renderHome(api);
    expect(await screen.findByRole("region", { name: "Your call" })).toBeInTheDocument();
    await settled();
    expect(screen.queryByText(/^All clear/)).toBeNull();
  });

  it("asks to turn on a provider when none is active, linking to Settings", async () => {
    renderHome({ providers: [{ key: "tasks", label: "Tasks", providers: [provider({ active: false })] }] });
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Turn on a provider (GitLab, Notion)");
    expect(within(alert).getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");
  });

  it("shows why the inbox could not be loaded, and no empty state or provider hint while providers fail too", async () => {
    const { settled } = renderHome({ inbox: failed("Database locked"), providers: failed("Down"), proposals: failed("Down") });
    expect(await screen.findByRole("alert")).toHaveTextContent("Database locked");
    await settled();
    expect(screen.getAllByRole("alert")).toHaveLength(1);
    expect(screen.queryByText(/^All clear/)).toBeNull();
    expect(screen.queryByRole("region", { name: "Your call" })).toBeNull();
  });

  it("treats failed proposals as none while still showing the inbox", async () => {
    const { settled } = renderHome({ inbox: { ...EMPTY, items: [checksItem()] }, proposals: failed("Down") });
    await settled();
    expect(screen.getByRole("region", { name: "Your call" })).toHaveTextContent("0 proposals, 0 sessions, items 7");
  });

  it("hands waiting sessions, decisions and work to their sections, and opens an item from Your call", async () => {
    const open = checksItem({ id: 7 });
    const snoozed = checksItem({ id: 8, title: "Later" });
    const { settled } = renderHome({
      inbox: { items: [open], snoozed: [snoozed], sessions: [session({ title: "Fix login" }), session({ id: 2, title: "Docs" })] },
      proposals: [proposal()],
    });
    await settled();
    expect(screen.getByRole("region", { name: "Session strip" })).toHaveTextContent("Fix login, Docs");
    expect(screen.getByRole("region", { name: "Your call" })).toHaveTextContent("1 proposals, 2 sessions, items 7 8");
    const work = screen.getByRole("region", { name: "Work" });
    expect(within(work).getByRole("heading", { name: "Work" }).nextSibling).toHaveTextContent("1");
    expect(within(work).getByRole("list")).toHaveTextContent("open 7; snoozed 8; focus none");

    fireEvent.click(screen.getByRole("button", { name: "Open 8" }));
    expect(within(work).getByRole("list")).toHaveTextContent("focus 8");
  });

  it("starts a session on an item with its kind's prompt and repository, and closes the draft", async () => {
    const { settled } = renderHome({ inbox: { ...EMPTY, items: [checksItem()] } });
    await settled();
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Start 7" }));
    const dialog = screen.getByRole("dialog", { name: "Start a session" });
    expect(dialog).toHaveTextContent("Checks failing: o/v2!3 Fix login");
    expect(dialog).toHaveTextContent("Fix the checks of https://gl/o/v2/-/merge_requests/3 (Fix login, o/v2!3) in o/v2.");
    expect(dialog).toHaveTextContent("in /w/v2 for item 7");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("drafts a session with the default prompt and no folder when prompts and workspace are unavailable", async () => {
    const { settled } = renderHome({ inbox: { ...EMPTY, items: [checksItem()] }, workspace: failed("Down"), prompts: failed("Down") });
    await settled();
    fireEvent.click(screen.getByRole("button", { name: "Start 7" }));
    const dialog = screen.getByRole("dialog", { name: "Start a session" });
    expect(within(dialog).getByText(/^Fix login/)).toHaveTextContent("Fix login https://gl/o/v2/-/merge_requests/3");
    expect(dialog).toHaveTextContent("in (no folder) for item 7");
  });
});
