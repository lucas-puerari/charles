import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import AgentsPage from "./page";
import { mockAgentsApi } from "@/test-utils/agents";
import { mockFetch, requestUrl } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const replace = vi.fn();
let search = "";
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(search),
}));

const AGENT = { id: 3, name: "Nightly", cli: "claude", prompt_id: 5, prompt_name: "Deps", model: null, effort: null, allowed_tools: [], created_at: "", updated_at: "" };

afterEach(() => {
  vi.restoreAllMocks();
  replace.mockReset();
  search = "";
});

describe("Agents page", () => {
  it("opens the agent named in the URL, and closing it clears the link", async () => {
    search = "agent=3";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const body = requestUrl(input) === "/api/agents" ? [AGENT] : [];
      return new Response(JSON.stringify(body), { status: 200 });
    });
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <AgentsPage />
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("dialog", { name: "Edit Nightly" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Edit Nightly" })).toBeNull());
    expect(replace).toHaveBeenCalledWith("/agents");
  });

  it("opens a new agent and an existing one from the table, closing without touching the URL", async () => {
    mockAgentsApi();
    wrap(<AgentsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Edit Nightly" }));
    expect(await screen.findByRole("dialog", { name: "Edit Nightly" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Edit Nightly" })).toBeNull());

    fireEvent.click(screen.getByRole("button", { name: "New agent" }));
    expect(await screen.findByRole("dialog", { name: "New agent" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "New agent" })).toBeNull());
    expect(replace).not.toHaveBeenCalled();
  });

  it("ignores a link to an agent that does not exist", async () => {
    search = "agent=99";
    mockAgentsApi();
    wrap(<AgentsPage />);
    expect(await screen.findByRole("button", { name: "Edit Nightly" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("deletes an agent after confirming, and can be cancelled", async () => {
    const sent = mockAgentsApi({ status: 204 });
    wrap(<AgentsPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Delete Nightly" }));
    const dialog = screen.getByRole("dialog", { name: "Delete Nightly?" });
    expect(dialog).toHaveTextContent("Its schedules are deleted too.");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(sent).toEqual([]);

    fireEvent.click(screen.getByRole("button", { name: "Delete Nightly" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(sent).toEqual([{ method: "DELETE", url: "/api/agents/3", body: null }]);
  });

  it("shows why the agents could not be loaded", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Database locked" }), { status: 500 }));
    wrap(<AgentsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Database locked");
    expect(screen.queryByRole("table")).toBeNull();
  });
});
