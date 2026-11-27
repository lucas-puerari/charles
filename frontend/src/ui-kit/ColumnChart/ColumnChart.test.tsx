import { fireEvent, render, screen, within } from "@testing-library/react";

import { ColumnChart } from "@/ui-kit";

const RUNS = [
  { key: "done", label: "Done", color: "green" },
  { key: "failed", label: "Failed", color: "red" },
];
const DATA = [
  { key: "a", label: "Nov 25", values: [3, 1] },
  { key: "b", label: "Nov 26", values: [0, 0] },
  { key: "c", label: "Nov 27", values: [4, 0] },
];

describe("ColumnChart", () => {
  it("stacks each column's values on one axis from 0, with a legend for several series", () => {
    render(<ColumnChart label="Runs per day" series={RUNS} data={DATA} format={String} height={100} />);
    const chart = screen.getByRole("figure", { name: "Runs per day" });
    expect(within(chart).getAllByRole("listitem").map((i) => i.textContent)).toEqual(["Done", "Failed", "", "", ""]);
    const columns = within(screen.getByRole("list", { name: "Runs per day, per column" })).getAllByRole("listitem");
    expect(columns.map((c) => c.getAttribute("aria-label"))).toEqual([
      "Nov 25: Done 3, Failed 1",
      "Nov 26: Done 0, Failed 0",
      "Nov 27: Done 4, Failed 0",
    ]);
    // Axis 0..4: a value of 4 is the full height, less the gap between segments; the top segment is rounded.
    const segments = screen.getAllByTestId("segment");
    expect(segments.map((s) => s.style.height)).toEqual(["73px", "23px", "98px"]);
    expect(segments.map((s) => s.style.borderRadius)).toEqual(["0", "4px 4px 0 0", "4px 4px 0 0"]);
  });

  it("shows a column's values on hover and focus", () => {
    render(<ColumnChart label="Runs per day" series={RUNS} data={DATA} format={(v) => `${String(v)} runs`} />);
    const [first, , last] = within(screen.getByRole("list", { name: "Runs per day, per column" })).getAllByRole("listitem");
    fireEvent.mouseEnter(first!);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Nov 25Done 3 runsFailed 1 runs");
    fireEvent.mouseLeave(screen.getByRole("list", { name: "Runs per day, per column" }).parentElement!);
    expect(screen.queryByRole("tooltip")).toBeNull();
    fireEvent.focus(last!);
    expect(screen.getByRole("tooltip")).toHaveTextContent("Nov 27Done 4 runsFailed 0 runs");
    fireEvent.blur(last!);
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

  it("has no legend for one series and still draws an axis when empty", () => {
    render(<ColumnChart label="Cost per day" series={[RUNS[0]!]} data={[{ key: "a", label: "Nov 27", values: [] }]} format={String} />);
    expect(screen.queryByRole("list", { name: "Legend" })).toBeNull();
    expect(screen.queryAllByTestId("segment")).toHaveLength(0);
    fireEvent.mouseEnter(screen.getByRole("listitem"));
    expect(screen.getByRole("tooltip")).toHaveTextContent("Nov 27Done 0");
  });
});
