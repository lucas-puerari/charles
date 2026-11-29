import { render, screen, within } from "@testing-library/react";

import { StatTile } from "@/ui-kit";

describe("StatTile", () => {
  it("shows a labelled value with its change and context", () => {
    render(<StatTile label="Cost" value="$12.40" delta="+20% vs previous 30 days" hint="API list prices" info="How it is counted" />);
    const tile = screen.getByRole("group", { name: "Cost" });
    expect(within(tile).getByText("$12.40")).toBeInTheDocument();
    expect(within(tile).getByText("+20% vs previous 30 days")).toBeInTheDocument();
    expect(within(tile).getByText("API list prices")).toBeInTheDocument();
    expect(within(tile).getByLabelText("How it is counted")).toBeInTheDocument();
  });

  it("leaves out what it is not given", () => {
    render(<StatTile label="Runs" value="3" delta={null} />);
    expect(screen.getByRole("group", { name: "Runs" }).querySelectorAll("p")).toHaveLength(2);
  });
});
