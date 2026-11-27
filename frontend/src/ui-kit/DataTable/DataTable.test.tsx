import { fireEvent, render, screen, within } from "@testing-library/react";

import { DataTable, type Column } from "@/ui-kit";
import { ROWS, type Row } from "@/test-utils/rows";

const COLUMNS: Column<Row>[] = [
  { key: "name", header: "Name", sortValue: (r) => r.name, render: (r) => r.name },
  { key: "cli", header: "CLI", hideBelow: "sm", render: (r) => r.cli },
];
const FILTERS = [
  {
    key: "cli",
    label: "CLI",
    options: [
      { value: "pi", label: "pi" },
      { value: "claude", label: "claude" },
    ],
    match: (r: Row, v: string) => r.cli === v,
  },
];

const bodyRows = () => within(screen.getByRole("table")).getAllByRole("row").slice(1);

describe("DataTable", () => {
  it("searches, filters, sorts and paginates", async () => {
    render(
      <DataTable
        label="Agents"
        rows={ROWS}
        columns={COLUMNS}
        rowKey={(r) => r.id}
        searchText={(r) => r.name}
        filters={FILTERS}
        pageSize={10}
        items="rows" empty="None."
        rowActions={(r) => <button type="button">Edit {r.name}</button>}
        toolbar={<span>extra</span>}
      />,
    );
    expect(bodyRows()).toHaveLength(10);
    expect(screen.getByText("extra")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Go to next page" }));
    expect(screen.getByText("Agent 11")).toBeInTheDocument();

    fireEvent.change(screen.getByRole("textbox", { name: "Search" }), { target: { value: "agent 2" } });
    expect(screen.getByText("12 of 30")).toBeInTheDocument(); // 2, 12, 20..29: every word, anywhere
    expect(screen.getByText("Agent 2")).toBeInTheDocument();

    fireEvent.mouseDown(screen.getByRole("combobox", { name: /CLI/ }));
    fireEvent.click(await screen.findByRole("option", { name: "pi" }));
    expect(bodyRows().map((r) => within(r).getAllByRole("cell")[0]!.textContent)).toEqual(["Agent 22", "Agent 25", "Agent 28"]);

    fireEvent.click(screen.getByRole("button", { name: "Name" })); // ascending
    fireEvent.click(screen.getByRole("button", { name: "Name" })); // descending
    expect(within(bodyRows()[0]!).getAllByRole("cell")[0]!).toHaveTextContent("Agent 28");
    fireEvent.click(screen.getByRole("button", { name: "Name" })); // back to the original order

    fireEvent.change(screen.getByRole("textbox", { name: "Search" }), { target: { value: "nobody" } });
    expect(screen.getByText("No rows match the search or filters.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear search and filters" }));
    expect(bodyRows()).toHaveLength(10);
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Rows per page/ }));
    fireEvent.click(await screen.findByRole("option", { name: "50" }));
    expect(bodyRows()).toHaveLength(30);
  });

  it("clears with the toolbar button and Escape, and shows the empty state", () => {
    const { unmount } = render(
      <DataTable rows={ROWS.slice(0, 3)} columns={COLUMNS} rowKey={(r) => r.id} searchText={(r) => r.name} items="rows" empty="None." />,
    );
    expect(screen.queryByRole("button", { name: "Go to next page" })).toBeNull(); // one page: no pagination
    const search = screen.getByRole("textbox", { name: "Search" });
    fireEvent.change(search, { target: { value: "Agent 1" } });
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(search).toHaveValue("");
    fireEvent.change(search, { target: { value: "x" } });
    fireEvent.keyDown(search, { key: "Escape" });
    expect(search).toHaveValue("");
    fireEvent.change(search, { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect(search).toHaveValue("");
    fireEvent.keyDown(search, { key: "Escape" }); // nothing to clear
    unmount();
    render(<DataTable rows={[]} columns={COLUMNS} rowKey={(r: Row) => r.id} items="rows" empty="No agents yet." />);
    expect(screen.getByText("No agents yet.")).toBeInTheDocument();
    render(<DataTable rows={[]} columns={COLUMNS} rowKey={(r: Row) => r.id} items="prompts" rowActions={() => null} />);
    expect(screen.getByText("No prompts yet.")).toHaveAttribute("colspan", String(COLUMNS.length + 1));
  });
});

describe("DataTable rows", () => {
  it("opens a row on click or Enter, but not from a button inside it, and marks the selected one", () => {
    const onRowClick = vi.fn();
    const onAction = vi.fn<(id: number) => void>();
    render(
      <DataTable
        rows={ROWS.slice(0, 3)}
        columns={COLUMNS}
        rowKey={(r) => r.id}
        items="rows" empty="None."
        onRowClick={onRowClick}
        selectedKey={2}
        rowActions={(r) => (
          <button type="button" onClick={() => { onAction(r.id); }}>
            Act {r.name}
          </button>
        )}
      />,
    );
    const [first, second] = bodyRows();
    expect(second).toHaveClass("Mui-selected");
    expect(first).not.toHaveClass("Mui-selected");

    fireEvent.click(within(first!).getByText("Agent 1"));
    expect(onRowClick).toHaveBeenLastCalledWith(ROWS[0]);

    fireEvent.keyDown(second!, { key: "Enter" });
    expect(onRowClick).toHaveBeenLastCalledWith(ROWS[1]);
    expect(onRowClick).toHaveBeenCalledTimes(2);

    fireEvent.keyDown(second!, { key: "ArrowDown" }); // not Enter: nothing opens
    const act = screen.getByRole("button", { name: "Act Agent 3" });
    fireEvent.keyDown(act, { key: "Enter" }); // Enter on a button in the row is the button's own
    fireEvent.click(act); // and so is a click
    expect(onAction).toHaveBeenCalledWith(3);
    expect(onRowClick).toHaveBeenCalledTimes(2);
  });

  it("marks no row when the selected key is null", () => {
    render(<DataTable rows={ROWS.slice(0, 2)} columns={COLUMNS} rowKey={(r) => r.id} items="rows" empty="None." selectedKey={null} />);
    expect(bodyRows().filter((r) => r.classList.contains("Mui-selected"))).toHaveLength(0);
    expect(bodyRows()[0]).not.toHaveAttribute("tabindex"); // not clickable without onRowClick
  });
});
