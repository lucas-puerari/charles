import { fireEvent, render, screen } from "@testing-library/react";

import { SearchableList } from "@/ui-kit";
import { ROWS, type Row } from "@/test-utils/rows";

describe("SearchableList", () => {
  it("filters the list and keeps the selection", () => {
    const onSelect = vi.fn();
    const { rerender } = render(
      <SearchableList
        items={ROWS.slice(0, 3)}
        itemKey={(r) => r.id}
        primary={(r) => r.name}
        secondary={(r) => r.cli}
        selected={2}
        onSelect={onSelect}
        label="Agents"
        empty="No agents."
        header={<span>head</span>}
      />,
    );
    expect(screen.getByText("head")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: "Search Agents" }), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("button", { name: /Agent 3/ }));
    expect(onSelect).toHaveBeenCalledWith(ROWS[2]);
    fireEvent.change(screen.getByRole("textbox", { name: "Search Agents" }), { target: { value: "zzz" } });
    expect(screen.getByText("Nothing matches.")).toBeInTheDocument();
    rerender(
      <SearchableList items={[]} itemKey={(r: Row) => r.id} primary={(r) => r.name} selected={null} onSelect={onSelect} label="Agents" empty="No agents." />,
    );
    expect(screen.getByText("No agents.")).toBeInTheDocument();
  });
});
