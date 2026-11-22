import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import PromptsPage from "@/app/prompts/page";
import { mockFetch } from "@/test-utils/fetch";
import { mockPromptsApi } from "@/test-utils/prompts";
import { typeIn, wrap } from "@/test-utils/render";

const replace = vi.fn();
let search = "";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
  useSearchParams: () => new URLSearchParams(search),
}));

afterEach(() => {
  vi.restoreAllMocks();
  replace.mockReset();
  search = "";
});

describe("Prompts page", () => {
  it("lists prompts in a table, opens the one in the URL, guards unsaved changes", async () => {
    search = "id=2";
    mockPromptsApi();
    wrap(<PromptsPage />);
    expect(await screen.findByLabelText(/^Name/)).toHaveValue("Spare");
    const table = screen.getByRole("table", { hidden: true }); // behind the open panel
    expect(within(table).getByText("Reviewer")).toBeInTheDocument();
    expect(within(table).getByRole("columnheader", { name: "Version", hidden: true })).toBeInTheDocument();
    expect(within(table).getByText("v3")).toBeInTheDocument();
    expect(within(table).getByText("Not used")).toBeInTheDocument();
    expect(within(table).getByText("You review MRs")).toBeInTheDocument();

    typeIn(/^Prompt\b/, "changed");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(await screen.findByText("Discard unsaved changes?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Keep editing" }));
    await waitFor(() => expect(screen.getByLabelText(/^Prompt\b/)).toHaveValue("changed"));
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    fireEvent.click(await screen.findByRole("button", { name: "Discard" }));
    await waitFor(() => expect(screen.queryByLabelText(/^Name/)).toBeNull());
    expect(replace).toHaveBeenLastCalledWith("/prompts");
  });

  it("creates from the panel, opens a row on click, and deletes only unused prompts", async () => {
    const sent = mockPromptsApi();
    wrap(<PromptsPage />);
    await screen.findByText("Spare");
    expect(screen.queryByLabelText(/^Name/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "New prompt" }));
    expect(screen.getByLabelText(/^Name/)).toHaveValue("");
    typeIn(/^Name/, "Author");
    typeIn(/^Prompt\b/, "You fix MRs");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(replace).toHaveBeenLastCalledWith("/prompts?id=9"));
    expect(sent[0]).toEqual({ method: "POST", url: "/api/prompts", body: { name: "Author", body: "You fix MRs", use_for: null } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByLabelText(/^Name/)).toBeNull());

    expect(screen.getByRole("button", { name: "Delete Review" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Edit Review" }));
    expect(await screen.findByLabelText(/^Name/)).toHaveValue("Review");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByLabelText(/^Name/)).toBeNull());

    fireEvent.click(screen.getByRole("button", { name: "Delete Spare" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(sent.at(-1)).toMatchObject({ method: "DELETE", url: "/api/prompts/2" }));
  });

  it("shows the empty table when there are no prompts", async () => {
    mockPromptsApi([]);
    wrap(<PromptsPage />);
    expect(await screen.findByText("No prompts yet.")).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Name/)).toBeNull();
  });

  it("saves an open prompt in place, keeping it open", async () => {
    search = "id=1";
    const sent = mockPromptsApi();
    wrap(<PromptsPage />);
    expect(await screen.findByLabelText(/^Name/)).toHaveValue("Review");
    typeIn(/^Name/, "Reviewer v2");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ method: "PUT", url: "/api/prompts/1", body: { name: "Reviewer v2" } });
    expect(replace).not.toHaveBeenCalled();
    expect(screen.getByLabelText(/^Name/)).toBeInTheDocument();
  });

  it("closes the panel when the prompt open in it is deleted", async () => {
    search = "id=2";
    const sent = mockPromptsApi();
    wrap(<PromptsPage />);
    expect(await screen.findByLabelText(/^Name/)).toHaveValue("Spare");
    fireEvent.click(screen.getByRole("button", { name: "Delete Spare", hidden: true }));
    fireEvent.click(within(screen.getByRole("dialog", { name: "Delete Spare?" })).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByLabelText(/^Name/)).toBeNull());
    expect(sent).toEqual([{ method: "DELETE", url: "/api/prompts/2", body: null }]);
    expect(replace).toHaveBeenLastCalledWith("/prompts");
  });

  it.each(["id=abc", "id=-1", "id=99"])("opens nothing for a link that names no prompt (%s)", async (query) => {
    search = query;
    mockPromptsApi();
    wrap(<PromptsPage />);
    expect(await screen.findByText("Spare")).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Name/)).toBeNull();
  });

  it("shows why the prompts could not be loaded", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Database locked" }), { status: 500 }));
    wrap(<PromptsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Database locked");
    expect(screen.queryByRole("table")).toBeNull();
  });
});
