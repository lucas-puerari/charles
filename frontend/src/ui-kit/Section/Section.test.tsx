import { render, screen, within } from "@testing-library/react";

import { MoreTile, Section, Tile, Tiles } from "@/ui-kit";

describe("Section and Tiles", () => {
  it("shows a titled section with count, note and actions, and tiles in a list", () => {
    render(
      <Section title="Sessions" count={3} note={<span>2 need you</span>} actions={<button>Refresh</button>}>
        <Tiles label="Online">
          <Tile>one</Tile>
          <Tile dense>two</Tile>
          <MoreTile count={4} href="/sessions" />
        </Tiles>
      </Section>,
    );
    const section = screen.getByRole("region", { name: "Sessions" });
    expect(within(section).getByRole("heading", { name: "Sessions" })).toBeInTheDocument();
    expect(within(section).getByText("3")).toBeInTheDocument();
    expect(within(section).getByText("2 need you")).toBeInTheDocument();
    expect(within(section).getByRole("button", { name: "Refresh" })).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Online" })).getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByRole("link", { name: "+4 more" })).toHaveAttribute("href", "/sessions");
  });
});
