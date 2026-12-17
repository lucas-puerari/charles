import { act, fireEvent, screen, waitFor } from "@testing-library/react";

import type { ProviderOut } from "@/lib/api";

import { ProviderAlerts, ProviderStatus } from "@/components/ProviderStatus";
import { mockFetch, requestUrl } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const provider = (over: Partial<ProviderOut> = {}): ProviderOut =>
  (({
    kind: "gitlab",
    name: "GitLab",
    category: "code_host",
    active: true,
    poll_seconds: 120,
    last_sync_at: "2026-11-17T10:00:00Z",
    last_error: null,
    ...over
  }) as ProviderOut);

const groups = () => [
  { key: "code", label: "Code", providers: [provider(), provider({ kind: "notion_tasks", name: "Notion", category: "tasks", active: false })] },
  { key: "docs", label: "Docs", providers: [provider({ kind: "notion_docs", name: "Notion", category: "docs", last_error: "ntn: timeout" })] },
];

/** Serves the providers at once and holds every sync until the returned function is called. */
function holdSync() {
  let release = () => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    if (requestUrl(input) === "/api/providers") return new Response(JSON.stringify(groups()), { status: 200 });
    await held;
    return new Response(JSON.stringify({}), { status: 200 });
  });
  return () => release();
}

describe("ProviderStatus", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows one chip per active provider and checks one on click", async () => {
    const calls = mockFetch((url) => (url === "/api/providers" ? groups() : {}));
    wrap(<ProviderStatus />);
    const gitlab = await screen.findByRole("button", { name: /^Code · GitLab: synced / });
    expect(screen.getByRole("button", { name: "Documentation · Notion: last sync failed. Check now" })).toHaveTextContent("failed");
    expect(screen.queryByRole("button", { name: /Tasks · Notion/ })).toBeNull();
    fireEvent.click(gitlab);
    await waitFor(() => expect(calls.some((c) => c.url === "/api/providers/gitlab/sync" && c.method === "POST")).toBe(true));
    expect(await screen.findByText("Code · GitLab synced")).toBeInTheDocument();
  });

  it("does not say a sync worked when it failed: the chip shows it", async () => {
    const calls = mockFetch((url) => (url === "/api/providers" ? groups() : provider({ last_error: "glab: 401" })));
    wrap(<ProviderStatus />);
    fireEvent.click(await screen.findByRole("button", { name: /^Code · GitLab: synced / }));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/providers/gitlab/sync")).toBe(true));
    await waitFor(() => expect(calls.filter((c) => c.url === "/api/providers").length).toBeGreaterThan(1));
    expect(screen.queryByText(/synced$/)).toBeNull();
  });

  it("shows a check in progress", async () => {
    const release = holdSync();
    wrap(<ProviderStatus />);
    fireEvent.click(await screen.findByRole("button", { name: /^Code · GitLab: synced / }));
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    release();
    await waitFor(() => expect(screen.queryByRole("progressbar")).toBeNull());
  });

  it("moves the sync age forward as time passes", async () => {
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "Date"] });
    try {
      vi.setSystemTime(new Date("2026-11-17T10:01:00Z"));
      mockFetch((url) => (url === "/api/providers" ? groups() : {}));
      wrap(<ProviderStatus />);
      const chip = await screen.findByRole("button", { name: /^Code · GitLab: synced / });
      const before = chip.getAttribute("aria-label");
      await act(async () => {
        vi.advanceTimersByTime(5 * 60_000);
      });
      expect(screen.getByRole("button", { name: /^Code · GitLab: synced / }).getAttribute("aria-label")).not.toBe(before);
    } finally {
      vi.useRealTimers();
    }
  });

  it("renders nothing without active providers", async () => {
    mockFetch(() => []);
    const { container } = wrap(<ProviderStatus />);
    await waitFor(() => expect(container).toBeEmptyDOMElement());
  });
});

describe("ProviderAlerts", () => {
  afterEach(() => vi.restoreAllMocks());

  it("alerts only on failing providers, with a retry", async () => {
    const calls = mockFetch((url) => (url === "/api/providers" ? groups() : {}));
    wrap(<ProviderAlerts />);
    expect(await screen.findByText("Documentation · Notion sync failed: ntn: timeout")).toBeInTheDocument();
    expect(screen.queryByText(/GitLab sync failed/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/providers/notion_docs/sync" && c.method === "POST")).toBe(true));
  });

  it("shows a retry in progress", async () => {
    const release = holdSync();
    wrap(<ProviderAlerts />);
    fireEvent.click(await screen.findByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Retry" })).toBeDisabled());
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    release();
    await waitFor(() => expect(screen.getByRole("button", { name: "Retry" })).toBeEnabled());
  });
});
