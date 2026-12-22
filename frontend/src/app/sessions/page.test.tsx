import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import type { SessionOut } from "@/lib/api";
import { sessionsUrl } from "@/lib/urls";

import SessionsPage from "./page";
import { mockFetch, requestUrl } from "@/test-utils/fetch";

const replace = vi.fn();
let search = "";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(search),
}));

const SESSION: SessionOut = {
  id: 5,
  cli: "claude",
  external_id: "abc",
  project_dir: "/w/v2",
  title: "Nightly review",
  model: "claude-opus-5-5",
  status: "idle",
  online: false,
  origin: "charles",
  started_at: null,
  last_event_at: "2026-11-17T11:30:00Z",
  turns: 1,
  requests: 1,
  tokens_in: 1,
  tokens_out: 1,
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
function mockApi() {
  const urls: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = requestUrl(input);
    urls.push(url);
    if (url.startsWith("/api/sessions")) {
      const other = {
        ...SESSION,
        id: 6,
        title: "Manual fix",
        trigger: "manual",
        source: "external",
      };
      return new Response(
        JSON.stringify({
          items: [{ ...SESSION, schedule_id: 3 }, other],
          total: 2,
        }),
        { status: 200 },
      );
    }
    if (url === "/api/schedules") {
      const schedule = {
        id: 3,
        agent_id: 1,
        agent_name: "Reviewer",
        every_minutes: 10,
        daily_at: null,
        enabled: true,
      };
      return new Response(JSON.stringify([schedule]), { status: 200 });
    }
    return new Response(
      JSON.stringify({ items: [], total: 0, available: true, reason: null }),
      { status: 200 },
    );
  });
  return urls;
}

const wrap = () =>
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <SessionsPage />
    </QueryClientProvider>,
  );

afterEach(() => {
  vi.restoreAllMocks();
  replace.mockReset();
  search = "";
});

describe("Sessions page", () => {
  it("builds links with the open conversation", () => {
    expect(sessionsUrl(null)).toBe("/sessions");
    expect(sessionsUrl(5)).toBe("/sessions?session=5");
  });

  it("starts the history filtered to a schedule's runs from the URL", async () => {
    search = "schedule=3";
    mockApi();
    wrap();
    expect(
      await screen.findByRole("combobox", { name: "Schedule" }),
    ).toHaveTextContent("Reviewer · Every 10 min");
    expect(await screen.findByText("Nightly review")).toBeInTheDocument();
    expect(screen.queryByText("Manual fix")).toBeNull();
    expect(screen.getByText("1 of 2")).toBeInTheDocument();
  });

  it("opens the conversation from the URL and closes it", async () => {
    search = "session=5";
    mockApi();
    wrap();
    expect(
      await screen.findByRole("heading", { name: "Recent sessions" }),
    ).toBeInTheDocument();
    fireEvent.click(
      await screen.findByRole("button", { name: "Close conversation" }),
    );
    await waitFor(() => expect(replace).toHaveBeenLastCalledWith("/sessions"));
    fireEvent.click(screen.getAllByText("Nightly review")[0]!);
    expect(replace).toHaveBeenLastCalledWith("/sessions?session=5");
  });

  it("lists one repository's sessions from the URL, keeps it while a conversation opens, and lets it go", async () => {
    search = "project=/w/v2";
    const urls = mockApi();
    wrap();
    expect((await screen.findByText("Project: w/v2")).closest("[title]")).toHaveAttribute("title", "/w/v2");
    expect(urls).toContain("/api/sessions?limit=200&project=%2Fw%2Fv2");
    expect(screen.queryByRole("combobox", { name: "Project" })).toBeNull(); // the chip is the scope
    fireEvent.click(await screen.findByText("Nightly review"));
    expect(replace).toHaveBeenLastCalledWith("/sessions?project=%2Fw%2Fv2&session=5");
    fireEvent.click(screen.getByTestId("CancelIcon"));
    expect(replace).toHaveBeenLastCalledWith("/sessions");
  });

    it("names the project when it has no sessions", async () => {
    search = "project=/w/empty";
    mockFetch((url) => (url.startsWith("/api/sessions?") ? { items: [], total: 0 } : []));
    wrap();
    expect(await screen.findByText("No running sessions in w/empty.")).toBeInTheDocument();
    expect(screen.getByText("No past sessions in w/empty.")).toBeInTheDocument();
  });

  it("opens a linked session that is not in the loaded page", async () => {
    search = "session=42";
    const old = {
      ...SESSION,
      id: 42,
      title: "Never active",
      last_event_at: null,
    };
    mockFetch((url) =>
      url === "/api/sessions/42"
        ? old
        : url.startsWith("/api/sessions?")
          ? { items: [SESSION], total: 1 }
          : { items: [], total: 0 },
    );
    wrap();
    // Two requests in a row (the page, then the session): more than the default second on a busy runner.
    expect(
      await screen.findByRole("button", { name: "Close conversation" }, { timeout: 5000 }),
    ).toBeInTheDocument();
  });

  it("says why a linked session could not be opened", async () => {
    search = "session=43";
    mockFetch((url) =>
      url === "/api/sessions/43"
        ? new Response(JSON.stringify({ detail: "Session not found" }), {
            status: 404,
          })
        : url.startsWith("/api/sessions?")
          ? { items: [SESSION], total: 1 }
          : { items: [], total: 0 },
    );
    wrap();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Session 43: Session not found",
    );
  });

  it("opens a running session from its own table", async () => {
    search = "";
    const running = {
      ...SESSION,
      id: 7,
      title: "Live fix",
      activity: "online" as const,
    };
    mockFetch((url) =>
      url.startsWith("/api/sessions?")
        ? { items: [running], total: 1 }
        : { items: [], total: 0 },
    );
    wrap();
    fireEvent.click(await screen.findByText("Live fix"));
    expect(replace).toHaveBeenLastCalledWith("/sessions?session=7");
  });

  it("shows why the sessions could not be loaded, with empty tables", async () => {
    mockFetch(
      () =>
        new Response(JSON.stringify({ detail: "Database locked" }), {
          status: 500,
        }),
    );
    wrap();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Database locked",
    );
    expect(screen.getByText("No past sessions yet.")).toBeInTheDocument();
  });
});
