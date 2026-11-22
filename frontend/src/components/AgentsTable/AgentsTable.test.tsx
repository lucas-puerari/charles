import { fireEvent, render, screen, within } from "@testing-library/react";

import { AgentsTable } from "@/components/AgentsTable";
import { AGENT } from "@/test-utils/agents";

afterEach(() => vi.restoreAllMocks());

describe("AgentsTable", () => {
  it("lists agents, and says when there are none", () => {
    const onEdit = vi.fn();
    const onDelete = vi.fn();
    const { unmount } = render(
      <AgentsTable agents={[AGENT]} onEdit={onEdit} onDelete={onDelete} />,
    );
    expect(screen.getByRole("link", { name: "Open prompt Deps" })).toHaveAttribute(
      "href",
      "/prompts?id=5",
    );
    fireEvent.click(screen.getByRole("button", { name: "Edit Nightly" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete Nightly" }));
    expect(onEdit).toHaveBeenCalledWith(AGENT);
    fireEvent.click(screen.getByText("Nightly"));
    expect(onEdit).toHaveBeenCalledTimes(2);
    expect(onDelete).toHaveBeenCalledWith(AGENT);
    unmount();
    render(<AgentsTable agents={[]} onEdit={onEdit} onDelete={onDelete} />);
    expect(screen.getByText("No agents yet.")).toBeInTheDocument();
  });

  it("shows model and effort, sorts by every column, searches and filters", async () => {
    const pi = { ...AGENT, id: 4, name: "Alpha", cli: "pi", prompt_id: 6, prompt_name: "Review", model: "anthropic/claude-opus-5-5", effort: "high" };
    render(<AgentsTable agents={[AGENT, pi]} onEdit={vi.fn()} onDelete={vi.fn()} />);
    const names = () => within(screen.getByRole("table")).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[0]!.textContent);
    expect(names()).toEqual(["Alpha", "Nightly"]); // by name to start
    expect(screen.getByTitle("anthropic/claude-opus-5-5")).toHaveTextContent("Opus 5.5");
    expect(screen.getByText("high")).toBeInTheDocument();
    expect(screen.getAllByText("Default")).toHaveLength(2); // Nightly's model and effort

    fireEvent.click(screen.getByRole("button", { name: "Prompt" }));
    expect(names()).toEqual(["Nightly", "Alpha"]); // Deps before Review
    fireEvent.click(screen.getByRole("button", { name: "CLI" }));
    expect(names()).toEqual(["Nightly", "Alpha"]); // claude before pi
    fireEvent.click(screen.getByRole("button", { name: "Model" }));
    fireEvent.click(screen.getByRole("button", { name: "Model" }));
    expect(names()).toEqual(["Alpha", "Nightly"]);
    fireEvent.click(screen.getByRole("button", { name: "Effort" }));
    fireEvent.click(screen.getByRole("button", { name: "Effort" }));
    expect(names()).toEqual(["Alpha", "Nightly"]);

    const search = screen.getByRole("textbox", { name: "Search" });
    fireEvent.change(search, { target: { value: "opus high" } });
    expect(names()).toEqual(["Alpha"]);
    fireEvent.change(search, { target: { value: "" } });

    fireEvent.mouseDown(screen.getByRole("combobox", { name: /CLI/ }));
    fireEvent.click(await screen.findByRole("option", { name: "claude" }));
    expect(names()).toEqual(["Nightly"]);
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Prompt/ }));
    fireEvent.click(await screen.findByRole("option", { name: "Review" }));
    expect(names()).toEqual(["Alpha"]);
  });
});
