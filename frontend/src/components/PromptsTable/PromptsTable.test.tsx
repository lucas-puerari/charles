import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import type { ReactNode } from "react";

import { PromptsTable, promptType } from "@/components/PromptsTable";
import type { PromptOut } from "@/lib/api";
import { REVIEW, SPARE } from "@/test-utils/prompts";

/** Starts sessions on failed checks; the body opens with a blank line and a heading. */
const CHECKS: PromptOut = { ...SPARE, id: 3, name: "Checks", body: "\n## Fix the checks\nThen push", use_for: "checks_failed", version: 2, updated_at: "2020-01-01T00:00:00Z" };
/** Starts sessions on a kind with no label, and has no text. */
const ODD: PromptOut = { ...SPARE, id: 4, name: "Odd", body: "", use_for: "custom_kind" };

/** Renders with the item kind labels already loaded, as the console has them. */
const show = (node: ReactNode) => {
  const client = new QueryClient();
  client.setQueryData(["item-kinds"], [{ key: "checks_failed", label: "Checks failing", session_label: "Fix pipeline" }]);
  return render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
};

const names = () =>
  within(screen.getByRole("table"))
    .getAllByRole("row")
    .slice(1)
    .map((r) => within(r).getAllByRole("cell")[0]!.textContent);

const pick = async (filter: RegExp, option: string) => {
  fireEvent.mouseDown(screen.getByRole("combobox", { name: filter }));
  fireEvent.click(await screen.findByRole("option", { name: option }));
};

describe("promptType", () => {
  it("is Session for a prompt that starts sessions from an item kind, Agent otherwise", () => {
    expect(promptType(REVIEW)).toBe("Agent");
    expect(promptType({ ...SPARE, use_for: "review_requested" })).toBe("Session");
    expect(promptType({ ...SPARE, included_by: ["Reviewer prompt"] })).toBe("Shared");
    expect(promptType({ ...REVIEW, included_by: ["Reviewer prompt"] })).toBe("Agent"); // an agent's own, included too
  });
});

describe("PromptsTable", () => {
  it("shows each prompt's type, version, first line, users, length and age", () => {
    show(<PromptsTable prompts={[REVIEW, SPARE, CHECKS, ODD]} onEdit={vi.fn()} onDelete={vi.fn()} />);
    expect(names()).toEqual(["Checks", "Odd", "Review", "Spare"]);
    const cells = (name: string) => within(screen.getByText(name).closest("tr")!).getAllByRole("cell").map((c) => c.textContent);
    expect(cells("Review")).toEqual(["Review", "Agent", "v3", "You review MRs", "Reviewer", "14", "-", ""]);
    expect(cells("Spare")[4]).toBe("Not used");
    expect(cells("Checks").slice(1, 6)).toEqual(["Session", "v2", "Fix the checks", "Checks failing", "28"]);
    expect(screen.getByText("Fix the checks")).toHaveAttribute("title", "Fix the checks");
    expect(screen.getAllByText("Session")[0]).toHaveAttribute("title", expect.stringMatching(/session starts with/));
    expect(cells("Odd").slice(3, 6)).toEqual(["", "custom_kind", "0"]); // an unlabelled kind shows as is
    expect(screen.getByTitle("2020-01-01T00:00:00Z")).toHaveTextContent(/d ago$/);
  });

  it("sorts by every sortable column", () => {
    show(<PromptsTable prompts={[REVIEW, SPARE, CHECKS, ODD]} onEdit={vi.fn()} onDelete={vi.fn()} />);
    const sortBy = (header: string) => fireEvent.click(screen.getByRole("button", { name: header }));
    sortBy("Type");
    expect(names().slice(0, 2)).toEqual(["Review", "Spare"]); // Agent before Session
    sortBy("Version");
    expect(names()).toEqual(["Spare", "Odd", "Checks", "Review"]);
    sortBy("Used by");
    expect(names().at(-1)).not.toBe("Spare");
    expect(names()[0]).toBe("Spare"); // used by nothing
    sortBy("Length");
    expect(names()).toEqual(["Odd", "Spare", "Review", "Checks"]);
    sortBy("Updated");
    sortBy("Updated");
    expect(names()[0]).toBe("Checks"); // the only one with a date, latest first
  });

  it("searches by name, agent, item kind and text, and filters by type and use", async () => {
    show(<PromptsTable prompts={[REVIEW, SPARE, CHECKS, ODD]} onEdit={vi.fn()} onDelete={vi.fn()} />);
    const search = screen.getByRole("textbox", { name: "Search" });
    fireEvent.change(search, { target: { value: "failing" } });
    expect(names()).toEqual(["Checks"]);
    fireEvent.change(search, { target: { value: "custom_kind" } });
    expect(names()).toEqual(["Odd"]);
    fireEvent.change(search, { target: { value: "reviewer" } });
    expect(names()).toEqual(["Review"]);
    fireEvent.change(search, { target: { value: "push" } });
    expect(names()).toEqual(["Checks"]);
    fireEvent.change(search, { target: { value: "" } });

    await pick(/Type/, "Session");
    expect(names()).toEqual(["Checks", "Odd"]);
    await pick(/Type/, "Agent");
    expect(names()).toEqual(["Review", "Spare"]);
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    await pick(/Use/, "Used by an agent, sessions or prompts");
    expect(names()).toEqual(["Checks", "Odd", "Review"]);
    await pick(/Use/, "Not used");
    expect(names()).toEqual(["Spare"]);
  });

  it("edits on a row click or the edit button, and deletes only prompts no agent uses", () => {
    const onEdit = vi.fn();
    const onDelete = vi.fn();
    show(<PromptsTable prompts={[REVIEW, SPARE]} onEdit={onEdit} onDelete={onDelete} />);
    fireEvent.click(screen.getByText("Spare"));
    expect(onEdit).toHaveBeenLastCalledWith(SPARE);
    fireEvent.click(screen.getByRole("button", { name: "Edit Review" }));
    expect(onEdit).toHaveBeenLastCalledWith(REVIEW);
    expect(screen.getByRole("button", { name: "Delete Review" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Delete Spare" }));
    expect(onDelete).toHaveBeenCalledWith(SPARE);
    expect(onEdit).toHaveBeenCalledTimes(2); // the delete button does not open the row
  });

  it("shows a shared block as used by the prompts that include it, which keeps it from being deleted", async () => {
    const shell = { ...SPARE, id: 9, name: "Shared: shell", included_by: ["Fix checks", "Reviewer prompt"] };
    show(<PromptsTable prompts={[shell, SPARE]} onEdit={vi.fn()} onDelete={vi.fn()} />);
    const row = screen.getByText("Shared: shell").closest("tr")!;
    expect(within(row).getByText("Shared")).toBeInTheDocument();
    expect(within(row).getByTitle("Included by Fix checks, Reviewer prompt")).toHaveTextContent("In 2 prompts");
    expect(within(row).getByRole("button", { name: "Delete Shared: shell" })).toBeDisabled();
    await pick(/Use/, "Not used");
    expect(names()).toEqual(["Spare"]);
    await pick(/Use/, "Used by an agent, sessions or prompts");
    expect(names()).toEqual(["Shared: shell"]);
  });

  it("says one prompt when one includes it", () => {
    show(<PromptsTable prompts={[{ ...SPARE, included_by: ["Fix checks"] }]} onEdit={vi.fn()} onDelete={vi.fn()} />);
    expect(screen.getByText("In 1 prompt")).toBeInTheDocument();
  });

  it("still shows prompts from a platform that does not list includes yet", () => {
    const { included_by: _, ...older } = SPARE;
    show(<PromptsTable prompts={[older]} onEdit={vi.fn()} onDelete={vi.fn()} />);
    expect(screen.getByText("Not used")).toBeInTheDocument();
  });

  it("says when there are no prompts", () => {
    show(<PromptsTable prompts={[]} onEdit={vi.fn()} onDelete={vi.fn()} />);
    expect(screen.getByText("No prompts yet.")).toBeInTheDocument();
  });
});
