import { fireEvent, render, screen, within } from "@testing-library/react";

import { RunTrajectories } from "@/components/RunTrajectories";
import { trajectories } from "@/test-utils/insights";

const strips = () => screen.queryAllByRole("img").map((s) => s.getAttribute("aria-label"));

describe("RunTrajectories", () => {
  it("shows patterns by agent, recurring failures and the latest runs' steps", () => {
    const open = vi.fn();
    render(<RunTrajectories data={trajectories()} onOpenSession={open} />);
    const section = screen.getByRole("region", { name: "Trajectories" });
    expect(within(section).getByText("1 could not be read")).toBeInTheDocument();
    const agents = screen.getByRole("table", { name: "Step patterns by agent" });
    expect(within(agents).getAllByRole("row")[1]).toHaveTextContent("Reviewer142 (50%)1 (100%)1 (100%)0");
    expect(within(screen.getByRole("table", { name: "Recurring failures" })).getByText("glab api: exit N")).toBeInTheDocument();
    expect(strips()).toEqual([
      "Steps of Ad hoc run: 2 steps, 0 failed",
      "Steps of Review MR 7: 5 steps, 2 failed, first 4 shown",
    ]);
    const cells = Array.from(screen.getByRole("img", { name: /Review MR 7/ }).children).map((c) => c.getAttribute("title"));
    expect(cells).toEqual(["1. Read", "2. Provider CLI failed: glab api: exit N", "3. Provider CLI failed: glab api: exit N", "4. Prompt"]);
    const runs = within(screen.getByRole("table", { name: "Latest runs' steps" })).getAllByRole("row").slice(1);
    expect(runs.map((r) => within(r).getAllByRole("cell")[2]!.textContent)).toEqual(["10m", "-"]); // Duration
    fireEvent.click(screen.getByRole("cell", { name: /Ad hoc run/ }));
    expect(open).toHaveBeenCalledWith(12);
  });

  it("keeps the latest runs to the agent picked, and back", () => {
    render(<RunTrajectories data={trajectories()} onOpenSession={vi.fn()} />);
    const agents = within(screen.getByRole("table", { name: "Step patterns by agent" }));
    fireEvent.click(agents.getByRole("cell", { name: "Reviewer" }));
    expect(screen.getByText("Latest runs of Reviewer")).toBeInTheDocument();
    expect(strips()).toEqual(["Steps of Review MR 7: 5 steps, 2 failed, first 4 shown"]);
    fireEvent.click(agents.getByRole("cell", { name: "No agent" }));
    expect(strips()).toEqual(["Steps of Ad hoc run: 2 steps, 0 failed"]);
    fireEvent.click(screen.getByRole("button", { name: "All agents" }));
    expect(strips()).toHaveLength(2);
    fireEvent.click(agents.getByRole("cell", { name: "Reviewer" }));
    fireEvent.click(agents.getByRole("cell", { name: "Reviewer" })); // picked again: all agents
    expect(screen.getByText("Latest runs")).toBeInTheDocument();
  });

  it("names a failed step with no signature, and says when nothing ended", () => {
    const failed = { category: "edit", failed: true, signature: null } as const;
    const run = { ...trajectories().recent[0]!, total: 1, steps: [failed] };
    const { rerender } = render(<RunTrajectories data={trajectories({ unreadable: 0, recent: [run] })} onOpenSession={vi.fn()} />);
    expect(screen.queryByText(/could not be read/)).toBeNull();
    expect(screen.getByRole("img").firstElementChild).toHaveAttribute("title", "1. Edit failed: no reason");
    rerender(<RunTrajectories data={trajectories({ runs: 0, by_agent: [], signatures: [], recent: [] })} onOpenSession={vi.fn()} />);
    expect(screen.getByText("No failed steps in this period.")).toBeInTheDocument();
  });
});
