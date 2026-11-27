import { fireEvent, screen, waitFor } from "@testing-library/react";

import { mockFetch } from "@/test-utils/fetch";
import { insights } from "@/test-utils/insights";
import { inApp, testClient, wrap } from "@/test-utils/render";

import AnalyticsPage from "./page";

const replace = vi.fn();
const push = vi.fn();
let search = "";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push }),
  useSearchParams: () => new URLSearchParams(search),
}));

describe("Analytics page", () => {
  beforeEach(() => {
    search = "";
    replace.mockClear();
    push.mockClear();
  });

  it("loads the period in the URL and switches period through the URL", async () => {
    search = "days=7";
    const calls = mockFetch((url) => (url.startsWith("/api/insights") ? insights() : [{ key: "review_requested", label: "Review requested", session_label: "" }]));
    wrap(<AnalyticsPage />);
    expect(await screen.findByRole("group", { name: "Cost" })).toBeInTheDocument();
    expect(calls.map((c) => c.url)).toContain("/api/insights?days=7");
    expect(await screen.findByText("Review requested")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Last 7 days" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: "Last 90 days" }));
    expect(replace).toHaveBeenCalledWith("/analytics?days=90");
    fireEvent.click(screen.getByRole("button", { name: "Last 7 days" })); // already on: stays
    expect(replace).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("cell", { name: "Review MR 42" }));
    expect(push).toHaveBeenCalledWith("/sessions?session=9");
  });

  it("keeps the last period on screen, dimmed, while the next one loads", async () => {
    mockFetch((url) => (url === "/api/insights?days=90" ? new Promise(() => undefined) : url.startsWith("/api/insights") ? insights() : []));
    const client = testClient();
    const { rerender } = wrap(<AnalyticsPage />, client);
    const tile = await screen.findByRole("group", { name: "Cost" });
    const dashboard = tile.closest(".MuiStack-root")!.parentElement!;
    expect(getComputedStyle(dashboard).opacity).toBe("1");
    search = "days=90";
    rerender(inApp(<AnalyticsPage />, client));
    await waitFor(() => expect(getComputedStyle(dashboard).opacity).toBe("0.6"));
    expect(screen.getByRole("group", { name: "Cost" })).toBeInTheDocument();
  });

  it("shows a failed read where the data would be", async () => {
    mockFetch((url) => (url.startsWith("/api/insights") ? new Response(JSON.stringify({ detail: "Database locked" }), { status: 500 }) : []));
    wrap(<AnalyticsPage />);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Database locked"));
  });
});
