import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { session } from "@/test-utils/sessions";

describe("SessionStrip", () => {
  it("opens the conversation on Home, with no arrows to other sessions, and closes without leaving", async () => {
    const { SessionStrip } = await import("@/components/SessionStrip");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ items: [], total: 0, available: true, reason: null }), { status: 200 }),
    );
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <SessionStrip sessions={[session({ id: 1, title: "First" }), session({ id: 2, title: "Second", status: "idle" })]} />
      </QueryClientProvider>,
    );
    const card = screen.getByRole("button", { name: "Open conversation: First" });
    expect(card).toHaveClass("MuiPaper-root"); // the whole card, including its padding, is clickable
    fireEvent.click(card);
    expect(screen.getByRole("region", { name: "Session" })).toHaveTextContent("First");
    expect(screen.queryByRole("button", { name: "Next" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Previous" })).toBeNull();
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/api/sessions/1/conversation"), expect.any(Object)));
    fireEvent.click(screen.getByRole("button", { name: "Close conversation" }));
    await waitFor(() => expect(screen.queryByRole("region", { name: "Session" })).toBeNull());
    expect(screen.getByRole("region", { name: "Sessions" })).toBeInTheDocument();
    fetchMock.mockRestore();
  });

  it("orders needs you, your turn, working, and caps the list", async () => {
    const { SessionStrip, MAX_SHOWN } = await import("@/components/SessionStrip");
    const sessions = Array.from({ length: MAX_SHOWN + 2 }, (_, i) =>
      session({
        id: i + 1,
        status: i === 0 ? "running" : i === 5 ? "waiting" : "idle",
        title: `S${i + 1}`,
        last_event_at: `2026-11-17T10:0${i}:00Z`,
      }),
    );
    render(<SessionStrip sessions={sessions} />);
    expect(screen.getByText("1 need you")).toBeInTheDocument();
    const labels = screen
      .getAllByText(/Needs you|Your turn|Working/)
      .map((n) => n.textContent);
    expect(labels[0]).toBe("Needs you");
    expect(labels).not.toContain("Working"); // the working one is beyond the cap
    expect(labels).toHaveLength(MAX_SHOWN);
    expect(screen.getByText("+2 more")).toBeInTheDocument();
  });

  it("shows no overflow chip for a few sessions", async () => {
    const { SessionStrip } = await import("@/components/SessionStrip");
    render(
      <SessionStrip
        sessions={[
          session({
            status: "running",
            title: null,
            project_dir: null,
            last_event_at: null,
            model: null,
          }),
          session({ id: 2, status: "custom" }),
        ]}
      />,
    );
    expect(screen.getByText("Working")).toBeInTheDocument();
    expect(screen.getByText("custom")).toBeInTheDocument();
    expect(screen.queryByText(/more/)).toBeNull();
    expect(screen.queryByText(/need you/)).toBeNull();
  });

  it("puts a session with no activity time first among equals", async () => {
    const { SessionStrip } = await import("@/components/SessionStrip");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ items: [], total: 0, available: true, reason: null }), { status: 200 }),
    );
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <SessionStrip
          sessions={[
            session({ id: 1, status: "idle", title: "Late", last_event_at: "2026-11-17T11:00:00Z" }),
            session({ id: 2, status: "idle", title: "Unknown", last_event_at: null }),
            session({ id: 3, status: "idle", title: "Early", last_event_at: "2026-11-17T10:00:00Z" }),
          ]}
        />
      </QueryClientProvider>,
    );
    const titles = screen.getAllByRole("button", { name: /^Open conversation/ }).map((b) => b.getAttribute("aria-label"));
    expect(titles).toEqual(["Open conversation: Unknown", "Open conversation: Early", "Open conversation: Late"]);
    fetchMock.mockRestore();
  });
});
