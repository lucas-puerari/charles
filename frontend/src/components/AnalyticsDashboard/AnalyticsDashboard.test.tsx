import { fireEvent, render, screen, within } from "@testing-library/react";

import { insights } from "@/test-utils/insights";

import { AnalyticsDashboard } from "./AnalyticsDashboard";

const TODAY = new Date(2026, 10, 27);

function show(data = insights(), onOpenSession = vi.fn()) {
  render(<AnalyticsDashboard data={data} kindLabels={{ review_requested: "Review requested" }} onOpenSession={onOpenSession} today={TODAY} />);
  return onOpenSession;
}

const tile = (name: string) => screen.getByRole("group", { name }).textContent;

describe("AnalyticsDashboard", () => {
  it("leads with the period's headline numbers", () => {
    show();
    expect(tile("Cost")).toBe("Cost$12.50+25% vs previous 7 days");
    expect(within(screen.getByRole("group", { name: "Cost" })).getByLabelText("At API list prices")).toBeInTheDocument();
    expect(tile("Tokens")).toBe("Tokens3K0% vs previous 7 days80% of input from cache");
    expect(tile("Runs")).toBe("Runs1089% succeeded, 6 scheduled");
    expect(tile("Median run")).toBe("Median run2mWaited 2s to start");
    expect(tile("Inbox resolved")).toBe("Inbox resolved34 arrived, 2 open now");
    expect(tile("Decisions")).toBe("Decisions220m to resolve, 0 open");
  });

  it("compares with an empty previous period only when this one has something", () => {
    const data = insights();
    show({ ...data, previous: { ...data.previous, cost: 0, tokens_in: 0, tokens_out: 0 }, totals: { ...data.totals, cost: 0 } });
    expect(tile("Cost")).toBe("Cost$0");
    expect(tile("Tokens")).toBe("Tokens3KNone in the previous 7 days80% of input from cache");
  });

  it("charts every day of the period, the days without usage at zero", () => {
    show();
    const columns = within(screen.getByRole("list", { name: "Cost per day, per column" })).getAllByRole("listitem");
    expect(columns).toHaveLength(7);
    expect(columns.at(-1)).toHaveAttribute("aria-label", "Nov 27: Cost $12.50");
    expect(columns[0]).toHaveAttribute("aria-label", "Nov 21: Cost $0");
    expect(screen.getByLabelText(/Cost is booked on the day Charles reads or prices it/)).toHaveAttribute("tabindex", "0");
    const runs = within(screen.getByRole("list", { name: "Runs per day, per column" })).getAllByRole("listitem");
    expect(runs.at(-2)).toHaveAttribute("aria-label", "Nov 26: Succeeded 8, Failed 1");
    expect(runs.at(-1)).toHaveAttribute("aria-label", "Nov 27: Succeeded 0, Failed 0");
  });

  it("ranks the cost by project, model and CLI", () => {
    show();
    const items = (name: string) => within(screen.getByRole("list", { name })).getAllByRole("listitem").map((i) => i.textContent);
    expect(items("Cost by project")).toEqual(["charles$10.00", "nova$2.50"]);
    expect(screen.getByLabelText("Main checkouts only: a worktree's cost counts for its main checkout.")).toHaveAttribute("tabindex", "0");
    expect(items("Cost by model")).toEqual(["Opus 5.5$12.50"]);
    expect(items("Cost by CLI")).toEqual(["claude$12.50"]);
  });

  it("breaks runs down by agent and prompt version, with the latest failures", () => {
    show();
    expect(screen.getByRole("region", { name: "Runs" })).toHaveTextContent("1 in progress");
    const agent = within(screen.getByRole("table", { name: "Runs by agent" })).getAllByRole("row")[1]!;
    expect(agent.textContent).toBe("Reviewer101 (10%)2m$4.00");
    const prompt = within(screen.getByRole("table", { name: "Runs by prompt version" })).getAllByRole("row")[1]!;
    expect(prompt.textContent).toBe("Reviewv3100");
    const failure = within(screen.getByRole("table", { name: "Latest failed runs" })).getAllByRole("row")[1]!;
    expect(failure.textContent).toBe("-Reviewer (scheduled)command too longReviewer45s");
  });

  it("shows how the inbox moved per kind, named when the kind is known", () => {
    show(insights({ inbox: { ...insights().inbox, by_kind: [...insights().inbox.by_kind, { kind: "mystery", arrived: 1, resolved: 0, open: 1 }] } }));
    const region = screen.getByRole("region", { name: "Inbox" });
    expect(region).toHaveTextContent("Median 2h from arrival to leaving the inbox");
    const rows = within(within(region).getByRole("table")).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual(["Review requested432", "mystery101"]);
  });

  it("opens a session that re-read the most context", () => {
    const onOpen = show();
    const top = within(screen.getByRole("table", { name: "Sessions that re-read the most context" })).getAllByRole("row")[1]!;
    expect(top).toHaveTextContent("1h 25m");
    fireEvent.click(screen.getByRole("cell", { name: "Review MR 42" }));
    expect(onOpen).toHaveBeenCalledWith(9);
  });

  it("names a session by its first prompt and says when a section is empty", () => {
    const data = insights();
    show({
      ...data,
      by_project: [],
      top_sessions: [{ ...data.top_sessions[0]!, title: null }],
      runs: { ...data.runs, active: 0, by_agent: [], by_prompt: [], recent_failures: [{ ...data.runs.recent_failures[0]!, agent: null, result: null }] },
    });
    expect(screen.getAllByText("Nothing in this period.")).toHaveLength(1);
    expect(screen.getByText("Untitled session")).toBeInTheDocument();
    expect(screen.getByText("No runs in this period.")).toBeInTheDocument();
    expect(screen.getByText("No runs from a saved prompt in this period.")).toBeInTheDocument();
    expect(screen.getByText("No reason recorded")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Runs" })).not.toHaveTextContent("in progress");
  });
});
