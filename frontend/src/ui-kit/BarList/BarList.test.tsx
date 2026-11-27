import { render, screen, within } from "@testing-library/react";

import { BarList } from "@/ui-kit";

describe("BarList", () => {
  it("sizes each bar against the largest", () => {
    render(
      <BarList
        label="Cost by project"
        bars={[
          { key: "a", label: "charles", value: 4, display: "$4.00" },
          { key: "b", label: "nova", value: 1, display: "$1.00" },
        ]}
      />,
    );
    const list = screen.getByRole("list", { name: "Cost by project" });
    expect(within(list).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["charles$4.00", "nova$1.00"]);
    expect(screen.getAllByTestId("bar").map((b) => b.style.width)).toEqual(["100%", "25%"]);
  });

  it("draws no bar length when every value is zero", () => {
    render(<BarList label="Cost" bars={[{ key: "a", label: "a", value: 0, display: "-" }]} />);
    expect(screen.getByTestId("bar").style.width).toBe("0%");
  });

  it("says when there is nothing to rank", () => {
    render(<BarList label="Cost" bars={[]} empty="No usage yet." />);
    expect(screen.queryByRole("list")).toBeNull();
    expect(screen.getByText("No usage yet.")).toBeInTheDocument();
  });

  it("has a default empty text", () => {
    render(<BarList label="Cost" bars={[]} />);
    expect(screen.getByText("Nothing in this period.")).toBeInTheDocument();
  });
});
