import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import type { PromptOut } from "@/lib/api";

import { isSaveShortcut, PromptEditor } from "@/components/PromptEditor";
import { requestUrl } from "@/test-utils/fetch";
import { REVIEW, SPARE, mockPromptsApi } from "@/test-utils/prompts";
import { typeIn, wrap } from "@/test-utils/render";

afterEach(() => vi.restoreAllMocks());

const leavePage = () => {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
};

describe("isSaveShortcut", () => {
  it("matches Cmd+S and Ctrl+S only", () => {
    expect(isSaveShortcut({ key: "s", metaKey: true, ctrlKey: false })).toBe(true);
    expect(isSaveShortcut({ key: "S", metaKey: false, ctrlKey: true })).toBe(true);
    expect(isSaveShortcut({ key: "s", metaKey: false, ctrlKey: false })).toBe(false);
    expect(isSaveShortcut({ key: "a", metaKey: true, ctrlKey: false })).toBe(false);
  });
});

describe("PromptEditor", () => {
  it("edits, counts, reverts by closing, and saves with the keyboard staying open", async () => {
    const sent = mockPromptsApi();
    const onSaved = vi.fn();
    const onClose = vi.fn();
    wrap(<PromptEditor prompt={REVIEW} onSaved={onSaved} onClose={onClose} />);
    expect(screen.getByText("Reviewer")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    typeIn(/^Prompt\b/, "Review harder");
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    expect(screen.getByText("13 / 20,000")).toBeInTheDocument();
    fireEvent.keyDown(screen.getByLabelText(/^Prompt\b/), { key: "s", metaKey: true });
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(sent).toEqual([{ method: "PUT", url: "/api/prompts/1", body: { name: "Review", body: "Review harder", use_for: null } }]);
    // Saved: nothing unsaved any more, the panel stays open for more edits.
    await waitFor(() => expect(screen.queryByText("Unsaved changes")).toBeNull());
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("renders the prompt as markdown in Preview, in a box as tall as the editor", () => {
    mockPromptsApi();
    wrap(<PromptEditor prompt={null} onSaved={() => {}} onClose={() => {}} />);
    expect(screen.getByText("Not used by any agent")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "History" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(screen.getByText("Nothing to preview yet.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    typeIn(/^Prompt\b/, "## Steps\n\n1. Review");
    expect(screen.getByLabelText(/^Prompt\b/)).toHaveAttribute("rows", "22");
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));
    expect(screen.getByRole("heading", { name: "Steps" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Prompt preview" })).toHaveTextContent("Review");
    fireEvent.click(screen.getByRole("button", { name: "Preview" })); // already shown: stays
    expect(screen.getByRole("heading", { name: "Steps" })).toBeInTheDocument();
  });

  it("lists revisions newest first, with why, and the selected markdown body", async () => {
    mockPromptsApi();
    wrap(<PromptEditor prompt={REVIEW} onSaved={() => {}} onClose={() => {}} />);
    expect(screen.getByText("Prompt · v3")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    const list = await screen.findByLabelText("Revisions");
    await within(list).findByText("v2");
    expect(within(list).getAllByRole("button").map((b) => b.textContent)).toEqual([
      expect.stringContaining("v3Current"), expect.stringContaining("v2"), expect.stringContaining("v1"),
    ]);
    expect(within(list).getByText("v2").closest("button")).toHaveTextContent("Restored version 1");
    fireEvent.click(within(list).getByText("v2"));
    expect(within(screen.getByRole("region", { name: "Revision body" })).getByRole("heading", { name: "Older text" })).toBeInTheDocument();
  });

  it("confirms a restore, refreshes the version and reseeds the form", async () => {
    const sent = mockPromptsApi();
    const onSaved = vi.fn();
    wrap(<PromptEditor prompt={REVIEW} onSaved={onSaved} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    fireEvent.click(await screen.findByText("v2"));
    fireEvent.click(screen.getByRole("button", { name: "Restore this version" }));
    expect(screen.getByText("Restore version 2?")).toBeInTheDocument();
    expect(screen.getByText("It becomes version 4; nothing is lost.")).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole("dialog", { name: "Restore version 2?" })).getByRole("button", { name: "Restore" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(expect.objectContaining({ version: 4, body: "## Older text" })));
    expect(sent).toContainEqual({ method: "POST", url: "/api/prompts/1/revisions/2/restore", body: null });
    expect(screen.getByText("Prompt · v4")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    expect(screen.getByLabelText(/^Prompt\b/)).toHaveValue("## Older text");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("disables restoring while the form has unsaved changes", async () => {
    const sent = mockPromptsApi();
    wrap(<PromptEditor prompt={REVIEW} onSaved={() => {}} onClose={() => {}} />);
    typeIn(/^Prompt\b/, "Unsaved");
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    fireEvent.click(await screen.findByText("v2"));
    expect(screen.getByRole("button", { name: "Restore this version" })).toBeDisabled();
    expect(screen.getByText("Save or discard unsaved changes before restoring.")).toBeInTheDocument();
    expect(sent).toEqual([]);
  });

  it("refuses a prompt over the limit and shows server errors", async () => {
    mockPromptsApi([], 409);
    wrap(<PromptEditor prompt={null} onSaved={() => {}} onClose={() => {}} />);
    typeIn(/^Name/, "Review");
    typeIn(/^Prompt\b/, "x".repeat(20001));
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    fireEvent.keyDown(screen.getByLabelText(/^Prompt\b/), { key: "s", ctrlKey: true });
    typeIn(/^Prompt\b/, "short");
    fireEvent.keyDown(screen.getByLabelText(/^Prompt\b/), { key: "x", ctrlKey: true });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Already exists")).toBeInTheDocument();
  });

  it("creates a prompt and reports it saved", async () => {
    const sent = mockPromptsApi();
    const onSaved = vi.fn();
    wrap(<PromptEditor prompt={null} onSaved={onSaved} onClose={() => {}} />);
    typeIn(/^Name/, "Triage");
    typeIn(/^Prompt\b/, "Sort the inbox");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(expect.objectContaining({ id: 9, name: "Triage" })));
    expect(sent).toEqual([{ method: "POST", url: "/api/prompts", body: { name: "Triage", body: "Sort the inbox", use_for: null } }]);
  });

  it("puts the saved prompt in the loaded list, in name order", async () => {
    mockPromptsApi();
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(["prompts"], [REVIEW, SPARE]);
    const onSaved = vi.fn();
    render(
      <QueryClientProvider client={client}>
        <PromptEditor prompt={REVIEW} onSaved={onSaved} onClose={() => {}} />
      </QueryClientProvider>,
    );
    typeIn(/^Name/, "Audit");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    const list = client.getQueryData<PromptOut[]>(["prompts"])!;
    expect(list.map((p) => [p.id, p.name])).toEqual([[1, "Audit"], [2, "Spare"]]);
  });

  it("asks before leaving the page only while there are unsaved changes", async () => {
    mockPromptsApi();
    wrap(<PromptEditor prompt={REVIEW} onSaved={() => {}} onClose={() => {}} />);
    expect(leavePage()).toBe(false);
    typeIn(/^Prompt\b/, "Review harder");
    expect(leavePage()).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByText("Unsaved changes")).toBeNull());
    expect(leavePage()).toBe(false);
  });

  it("keeps a kind no provider reports anymore selectable", async () => {
    mockPromptsApi();
    wrap(<PromptEditor prompt={{ ...REVIEW, use_for: "jira_ticket" }} onSaved={() => {}} onClose={() => {}} />);
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Start sessions for" }));
    expect(await screen.findByRole("option", { name: "jira_ticket" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Checks failing" })).toBeInTheDocument();
  });

  it("starts sessions of a kind from the prompt, or of none", async () => {
    const sent = mockPromptsApi();
    wrap(<PromptEditor prompt={REVIEW} onSaved={() => {}} onClose={() => {}} />);
    expect(screen.getByText(/Optional: the kind of inbox item/)).toBeInTheDocument();
    const kind = screen.getByRole("combobox", { name: "Start sessions for" });
    fireEvent.mouseDown(kind);
    fireEvent.click(await screen.findByRole("option", { name: "Checks failing" }));
    expect(screen.getByText(/Placeholders: \{\{url\}\}, \{\{title\}\}/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ method: "PUT", body: { use_for: "checks_failed" } });

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Start sessions for" }));
    fireEvent.click(await screen.findByRole("option", { name: "No item kind" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent).toHaveLength(2));
    expect(sent[1]).toMatchObject({ method: "PUT", body: { use_for: null } });
  });

  it("shows why the history could not be loaded", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      requestUrl(input).endsWith("/revisions")
        ? new Response(JSON.stringify({ detail: "History unavailable" }), { status: 500 })
        : new Response(JSON.stringify([REVIEW]), { status: 200 }),
    );
    wrap(<PromptEditor prompt={REVIEW} onSaved={() => {}} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    expect(await screen.findByText("History unavailable")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Revision body" })).toBeNull();
  });

  it("shows a failed restore, and forgets it once the confirmation is cancelled", async () => {
    mockPromptsApi(undefined, 409);
    wrap(<PromptEditor prompt={REVIEW} onSaved={() => {}} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    fireEvent.click(await screen.findByText("v2"));
    fireEvent.click(screen.getByRole("button", { name: "Restore this version" }));
    const dialog = screen.getByRole("dialog", { name: "Restore version 2?" });
    fireEvent.click(within(dialog).getByRole("button", { name: "Restore" }));
    expect(await within(dialog).findByText("Already exists")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Restore version 2?" })).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Restore this version" }));
    expect(screen.getByRole("dialog", { name: "Restore version 2?" })).toBeInTheDocument();
    expect(screen.queryByText("Already exists")).toBeNull();
  });

  it("does not restore over changes made after asking", async () => {
    const sent = mockPromptsApi();
    wrap(<PromptEditor prompt={REVIEW} onSaved={() => {}} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    fireEvent.click(await screen.findByText("v2"));
    fireEvent.click(screen.getByRole("button", { name: "Restore this version" }));
    typeIn(/^Name/, "Edited meanwhile");
    fireEvent.click(within(screen.getByRole("dialog", { name: "Restore version 2?" })).getByRole("button", { name: "Restore" }));
    expect(sent).toEqual([]);
  });
});
