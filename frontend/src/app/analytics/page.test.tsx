import { fireEvent, screen, waitFor } from "@testing-library/react";

import { isoDay } from "@/lib/insights";
import { mockFetch } from "@/test-utils/fetch";
import { insights, trajectories } from "@/test-utils/insights";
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
    const calls = mockFetch((url) =>
      url.startsWith("/api/insights/trajectories")
        ? trajectories()
        : url.startsWith("/api/insights")
          ? insights()
          : [{ key: "review_requested", label: "Review requested", session_label: "" }],
    );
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
    expect(calls.map((c) => c.url)).toContain("/api/insights/trajectories?days=7");
    fireEvent.click(await screen.findByRole("cell", { name: /Review MR 7/ }));
    expect(push).toHaveBeenCalledWith("/sessions?session=11");
  });

  it("reads a from-to range from the URL and moves it through the date fields", async () => {
    search = "from=2026-10-01&to=2026-10-03";
    const calls = mockFetch((url) => (url.startsWith("/api/insights/trajectories") ? trajectories() : url.startsWith("/api/insights") ? insights() : []));
    wrap(<AnalyticsPage />);
    expect(await screen.findByRole("group", { name: "Cost" })).toBeInTheDocument();
    expect(calls.map((c) => c.url)).toEqual(
      expect.arrayContaining(["/api/insights?from=2026-10-01&to=2026-10-03", "/api/insights/trajectories?from=2026-10-01&to=2026-10-03"]),
    );
    const from = screen.getByLabelText("From");
    const to = screen.getByLabelText("To");
    expect(from).toHaveValue("2026-10-01");
    expect(to).toHaveValue("2026-10-03");
    expect(to).toHaveAttribute("max", isoDay(new Date()));
    for (const p of ["7", "30", "90"]) expect(screen.getByRole("button", { name: `Last ${p} days` })).toHaveAttribute("aria-pressed", "false");
    fireEvent.change(from, { target: { value: "2026-09-20" } });
    expect(replace).toHaveBeenLastCalledWith("/analytics?from=2026-09-20&to=2026-10-03");
    fireEvent.change(to, { target: { value: "" } }); // half typed: nothing yet
    expect(replace).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Last 30 days" }));
    expect(replace).toHaveBeenLastCalledWith("/analytics");
  });

  it("shows a preset's days in the date fields", async () => {
    mockFetch((url) => (url.startsWith("/api/insights/trajectories") ? trajectories() : url.startsWith("/api/insights") ? insights() : []));
    wrap(<AnalyticsPage />);
    await screen.findByRole("group", { name: "Cost" });
    expect(screen.getByLabelText("To")).toHaveValue(isoDay(new Date()));
  });

  it("keeps the last period on screen, dimmed, while the next one loads", async () => {
    mockFetch((url) =>
      url.endsWith("days=90") ? new Promise(() => undefined) : url.startsWith("/api/insights/trajectories") ? trajectories() : url.startsWith("/api/insights") ? insights() : [],
    );
    const client = testClient();
    const { rerender } = wrap(<AnalyticsPage />, client);
    const tile = await screen.findByRole("group", { name: "Cost" });
    const dashboard = tile.closest(".MuiStack-root")!.parentElement!;
    expect(getComputedStyle(dashboard).opacity).toBe("1");
    search = "days=90";
    rerender(inApp(<AnalyticsPage />, client));
    const section = screen.getByRole("region", { name: "Trajectories" }).parentElement!;
    await waitFor(() => {
      expect(getComputedStyle(dashboard).opacity).toBe("0.6");
      expect(getComputedStyle(section).opacity).toBe("0.6");
    });
    expect(screen.getByRole("group", { name: "Cost" })).toBeInTheDocument();
  });

  it("shows a failed read where the data would be", async () => {
    mockFetch((url) => (url.startsWith("/api/insights") ? new Response(JSON.stringify({ detail: "Database locked" }), { status: 500 }) : []));
    wrap(<AnalyticsPage />);
    await waitFor(() => expect(screen.getAllByRole("alert").map((a) => a.textContent)).toEqual(["Database locked", "Database locked"]));
  });
});
