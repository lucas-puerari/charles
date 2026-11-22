import { fireEvent, render, screen, within } from "@testing-library/react";

import { MoreTile, Tile, Tiles } from "@/ui-kit";

describe("Tiles", () => {
  it("lists its tiles under a name", () => {
    render(
      <Tiles label="Providers">
        <Tile>GitLab</Tile>
        <Tile dense>Notion</Tile>
      </Tiles>,
    );
    const list = screen.getByRole("list", { name: "Providers" });
    expect(within(list).getAllByRole("listitem").map((t) => t.textContent)).toEqual(["GitLab", "Notion"]);
    expect(within(list).queryByRole("button")).toBeNull();
  });

  it("makes a tile with onClick a named button inside its list item", () => {
    const onClick = vi.fn();
    render(
      <Tiles>
        <Tile onClick={onClick} label="Open session Fix login">
          Fix login
        </Tile>
      </Tiles>,
    );
    fireEvent.click(within(screen.getByRole("listitem")).getByRole("button", { name: "Open session Fix login" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("ends with a link to the full list when not everything fits", () => {
    render(
      <Tiles>
        <Tile>One</Tile>
        <MoreTile count={7} href="/sessions" />
      </Tiles>,
    );
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[1]!).getByRole("link", { name: "+7 more" })).toHaveAttribute("href", "/sessions");
  });
});
