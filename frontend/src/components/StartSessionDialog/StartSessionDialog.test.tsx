import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import type { ItemOut, RunIn } from "@/lib/api";
import { runFromItem } from "@/lib/items";

import { StartSessionDialog } from "@/components/StartSessionDialog";
import { PROMPTS, checksItem } from "@/test-utils/items";
import { requestBody, requestUrl } from "@/test-utils/fetch";

describe("StartSessionDialog", () => {
  afterEach(() => vi.restoreAllMocks());

  function renderDialog(onClose = vi.fn()) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <StartSessionDialog initial={runFromItem(checksItem(), [], PROMPTS)} item={checksItem()} onClose={onClose} />
      </QueryClientProvider>,
    );
    return onClose;
  }

  function api(posts: unknown[]) {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = requestUrl(input);
      if (init?.method === "POST") posts.push(requestBody(init));
      const body =
        url === "/api/workspace"
          ? { folders: ["/w"], repos: [{ path: "/w/v2", name: "v2", remote: "o/v2", worktree: false }] }
          : url === "/api/runs/clis"
            ? ["claude", "pi"]
            : url === "/api/prompts"
              ? PROMPTS
              : url === "/api/agents"
                ? [{ id: 4, name: "Triage", cli: "opencode", prompt_id: 1, prompt_name: "Triage notes" }]
                : { id: 1 };
      return new Response(JSON.stringify(body), { status: url === "/api/runs" ? 201 : 200 });
    });
  }

  function renderWithPrompts(onClose = vi.fn()) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(["prompts"], PROMPTS); // the home page has loaded them already
    render(
      <QueryClientProvider client={client}>
        <StartSessionDialog initial={runFromItem(checksItem(), [], PROMPTS)} item={checksItem()} onClose={onClose} />
      </QueryClientProvider>,
    );
    return onClose;
  }

  it("takes the instructions from the item kind's prompt, read only, and another prompt on request", async () => {
    api([]);
    renderWithPrompts();
    expect(screen.getByRole("heading", { name: "Checks failing: o/v2!3 Fix login" })).toBeInTheDocument();
    const select = screen.getByRole("combobox", { name: "Prompt" });
    expect(select).toHaveTextContent("Fix failing checks");
    const text = screen.getByRole("region", { name: "Instructions" });
    expect(text).toHaveTextContent("Fix the checks of https://gl/o/v2/-/merge_requests/3 (Fix login, o/v2!3) in o/v2.");
    expect(within(text).queryByRole("textbox")).toBeNull(); // they come from the prompt: edit them in Prompts
    expect(screen.getByRole("link", { name: "Edit this prompt" })).toHaveAttribute("href", "/prompts?id=11");
    fireEvent.mouseDown(select);
    fireEvent.click(screen.getByRole("option", { name: "Plain" }));
    expect(screen.getByRole("region", { name: "Instructions" })).toHaveTextContent("Do Fix login carefully");
  });

  it("starts in the chosen repository with an agent or a bare CLI", async () => {
    const posts: unknown[] = [];
    api(posts);
    const onClose = renderWithPrompts();
    expect(screen.getByRole("button", { name: "Start" })).toBeDisabled(); // repository missing
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: /Repository/ }));
    fireEvent.click(await screen.findByRole("option", { name: /v2/ }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Agent or CLI" }));
    fireEvent.click(await screen.findByRole("option", { name: "Triage" }));
    expect(screen.getByText("opencode, with Triage notes before the instructions")).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Agent or CLI" }));
    fireEvent.click(await screen.findByRole("option", { name: "pi" }));
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(posts[0]).toMatchObject({ project_dir: "/w/v2", cli: "pi", agent_id: null, source_item_id: 7 });
    expect((posts[0] as { prompt: string }).prompt).toContain("Fix the checks of");
  });

  it("starts with an agent: its CLI, its id", async () => {
    const posts: unknown[] = [];
    api(posts);
    const onClose = renderWithPrompts();
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: /Repository/ }));
    fireEvent.click(await screen.findByRole("option", { name: /v2/ }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Agent or CLI" }));
    fireEvent.click(await screen.findByRole("option", { name: "Triage" }));
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(posts[0]).toMatchObject({ agent_id: 4, cli: "opencode", project_dir: "/w/v2" });
  });

  it("shows long instructions in part, then all", () => {
    api([]);
    const long = { ...PROMPTS[0]!, body: Array.from({ length: 16 }, (_, i) => `line ${i + 1}`).join("\n") };
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(["prompts"], [long]);
    render(
      <QueryClientProvider client={client}>
        <StartSessionDialog initial={runFromItem(checksItem(), [], [long])} item={checksItem()} onClose={vi.fn()} />
      </QueryClientProvider>,
    );
    const text = screen.getByRole("region", { name: "Instructions" });
    expect(text).not.toHaveTextContent("line 16");
    fireEvent.click(screen.getByRole("button", { name: "Show all (16 lines)" }));
    expect(text).toHaveTextContent("line 16");
    fireEvent.click(screen.getByRole("button", { name: "Show less" }));
    expect(text).not.toHaveTextContent("line 16");
  });

  it("without a prompt for the kind, starts from the title and link", () => {
    api([]);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(["prompts"], PROMPTS);
    const review = checksItem({ kind: "review_requested" });
    render(
      <QueryClientProvider client={client}>
        <StartSessionDialog initial={runFromItem(review, [], PROMPTS)} item={review} onClose={vi.fn()} />
      </QueryClientProvider>,
    );
    expect(screen.getByRole("region", { name: "Instructions" })).toHaveTextContent("Fix login https://gl/o/v2/-/merge_requests/3");
    expect(screen.getByText(/No prompt for this kind of item/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Edit this prompt" })).toBeNull();
  });

  it("asks for a workspace first, shows errors, and renders nothing without an item", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      requestUrl(input) === "/api/workspace"
        ? new Response(JSON.stringify({ folders: [], repos: [] }), { status: 200 })
        : new Response(JSON.stringify({ detail: "Set up the workspace in Preferences first" }), { status: 400 }),
    );
    renderDialog();
    expect(await screen.findByText(/Choose your workspace folders first/)).toBeInTheDocument();
    const { container } = render(
      <QueryClientProvider client={new QueryClient()}>
        <StartSessionDialog initial={null} onClose={() => {}} />
      </QueryClientProvider>,
    );
    expect(container).toBeEmptyDOMElement();
  });

  function renderRun(initial: RunIn, item?: ItemOut) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    client.setQueryData(["prompts"], PROMPTS);
    const onClose = vi.fn();
    render(
      <QueryClientProvider client={client}>
        <StartSessionDialog initial={initial} item={item} onClose={onClose} />
      </QueryClientProvider>,
    );
    return onClose;
  }

  const pickRepo = async () => {
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: /Repository/ }));
    fireEvent.click(await screen.findByRole("option", { name: /v2/ }));
  };

  it("starts with the agent the draft names", async () => {
    const posts: unknown[] = [];
    api(posts);
    const onClose = renderRun({ ...runFromItem(checksItem(), [], PROMPTS), agent_id: 4 }, checksItem());
    expect(await screen.findByText("opencode, with Triage notes before the instructions")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Agent or CLI" })).toHaveTextContent("Triage");
    await pickRepo();
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(posts[0]).toMatchObject({ agent_id: 4, cli: "opencode" });
  });

  it("falls back to the draft's CLI when its agent is gone", async () => {
    const posts: unknown[] = [];
    api(posts);
    vi.spyOn(console, "warn").mockImplementation(() => {}); // MUI warns about the value it does not offer
    const initial = { ...runFromItem(checksItem(), [], PROMPTS), agent_id: 99 };
    const onClose = renderRun(initial, checksItem());
    expect(screen.getByText("No agent: the CLI with these instructions only")).toBeInTheDocument();
    await pickRepo();
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(posts[0]).toMatchObject({ agent_id: null, cli: initial.cli });
  });

  it("without an item, shows the chosen prompt as written", () => {
    api([]);
    renderRun(runFromItem(checksItem(), [], PROMPTS));
    expect(screen.getByText(/No prompt for this kind of item/)).toBeInTheDocument(); // none preselected without an item
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Prompt" }));
    fireEvent.click(screen.getByRole("option", { name: "Plain" }));
    expect(screen.getByRole("region", { name: "Instructions" })).toHaveTextContent("Do {{title}} carefully");
    expect(screen.getByRole("link", { name: "Edit this prompt" })).toHaveAttribute("href", "/prompts?id=13");
  });
});
