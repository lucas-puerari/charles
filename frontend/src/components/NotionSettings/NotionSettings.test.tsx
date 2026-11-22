import { fireEvent, screen, within } from "@testing-library/react";

import { NotionSettings } from "@/components/NotionSettings";
import { mockFetch } from "@/test-utils/fetch";
import { provider } from "@/test-utils/providers";
import { wrap } from "@/test-utils/render";

const SOURCES = [
  { id: "ds1-aaaa", title: "Tasks" },
  { id: "ds2-bbbb", title: "Untitled" },
];
const SCHEMA = [
  { name: "Status", type: "status", options: ["Not started", "In progress", "Done"] },
  { name: "Stage", type: "select", options: ["Backlog", "Review"] },
  { name: "Owner", type: "people", options: [] },
];

function mockNotion(schema: unknown[] = SCHEMA) {
  return mockFetch((url) => (url === "/api/providers/notion/sources" ? SOURCES : url.startsWith("/api/providers/notion/sources/") ? schema : {}));
}

const renderSettings = (config: Record<string, unknown> = {}) => {
  const onSave = vi.fn();
  wrap(<NotionSettings provider={provider({ config })} onSave={onSave} />);
  return onSave;
};

describe("NotionSettings", () => {
  afterEach(() => vi.restoreAllMocks());

  it("starts with the database only, and picking one resets what depended on the old one", async () => {
    const calls = mockNotion();
    const onSave = renderSettings();
    expect(screen.queryByLabelText("Status property")).toBeNull();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Task database" }));
    const list = within(await screen.findByRole("listbox"));
    // Same-named databases are told apart by a short id.
    expect(list.getByRole("option", { name: /Untitled\s*ds2bbbb/ })).toBeInTheDocument();
    fireEvent.click(list.getByRole("option", { name: /Tasks/ }));
    expect(onSave).toHaveBeenCalledWith({
      source_id: "ds1-aaaa",
      source_title: "Tasks",
      status_property: "",
      statuses: [],
      assignee_property: "",
    });
    // No schema is read before a database is chosen.
    expect(calls.map((c) => c.url)).toEqual(["/api/providers/notion/sources"]);
  });

  it("clears the database", async () => {
    mockNotion();
    const onSave = renderSettings({ source_id: "ds1-aaaa" });
    expect(await screen.findByDisplayValue("Tasks")).toBeInTheDocument();
    fireEvent.click(screen.getAllByTitle("Clear")[0]!);
    expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ source_id: "", source_title: "" }));
  });

  it("offers the status properties of the database, the first by default, and resets the statuses on a change", async () => {
    const calls = mockNotion();
    const onSave = renderSettings({ source_id: "ds1-aaaa" });
    const prop = await screen.findByRole("combobox", { name: "Status property" });
    expect(prop).toHaveTextContent("Status");
    expect(calls.map((c) => c.url)).toContain("/api/providers/notion/sources/ds1-aaaa");
    fireEvent.mouseDown(prop);
    const list = within(await screen.findByRole("listbox"));
    // A people property says who, not where a task stands.
    expect(list.getAllByRole("option").map((o) => o.textContent)).toEqual(["Status", "Stage"]);
    fireEvent.click(list.getByRole("option", { name: "Stage" }));
    expect(onSave).toHaveBeenCalledWith({ status_property: "Stage", status_type: "select", statuses: [] });
  });

  it("follows the chosen statuses of the chosen property", async () => {
    mockNotion();
    const onSave = renderSettings({ source_id: "ds1-aaaa", status_property: "Stage", statuses: ["Review"] });
    expect(await screen.findByRole("combobox", { name: "Status property" })).toHaveTextContent("Stage");
    expect(screen.getByRole("button", { name: "Review" })).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Statuses that need attention" }));
    fireEvent.click(within(await screen.findByRole("listbox")).getByRole("option", { name: "Backlog" }));
    expect(onSave).toHaveBeenCalledWith({ status_property: "Stage", status_type: "select", statuses: ["Review", "Backlog"] });
  });

  it("asks which people property means assigned to me", async () => {
    mockNotion();
    const onSave = renderSettings({ source_id: "ds1-aaaa" });
    const who = await screen.findByRole("combobox", { name: /Assigned to me via/ });
    expect(screen.getByText("The property that says who a task is assigned to")).toBeInTheDocument();
    fireEvent.mouseDown(who);
    fireEvent.click(within(await screen.findByRole("listbox")).getByRole("option", { name: "Owner" }));
    expect(onSave).toHaveBeenCalledWith({ assignee_property: "Owner" });
  });

  it("does not ask for an assignee when the database has no people property", async () => {
    mockNotion(SCHEMA.slice(0, 1));
    renderSettings({ source_id: "ds1-aaaa" });
    await screen.findByRole("combobox", { name: "Status property" });
    expect(screen.queryByRole("combobox", { name: /Assigned to me via/ })).toBeNull();
  });

  it("shows nothing more for a database without a status property", async () => {
    const calls = mockNotion([{ name: "Owner", type: "people", options: [] }]);
    renderSettings({ source_id: "ds1-aaaa" });
    await vi.waitFor(() => expect(calls.map((c) => c.url)).toContain("/api/providers/notion/sources/ds1-aaaa"));
    expect(screen.queryByRole("combobox", { name: "Status property" })).toBeNull();
    expect(screen.queryByRole("combobox", { name: /Assigned to me via/ })).toBeNull();
  });
});
