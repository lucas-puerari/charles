import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import IntegrationsPage from "./page";
import { requestUrl } from "@/test-utils/fetch";

vi.mock("@/components/ProviderCard", () => ({ ProviderCard: ({ p }: { p: { name: string } }) => <article>{p.name}</article> }));

const categories = [
  { key: "code_host", label: "Code", providers: [{ kind: "gitlab", name: "GitLab" }] },
  { key: "tasks", label: "Tasks", providers: [{ kind: "notion_tasks", name: "Notion tasks" }] },
  { key: "docs", label: "Documentation", providers: [{ kind: "notion_docs", name: "Notion docs" }] },
];

const wrap = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <IntegrationsPage />
    </QueryClientProvider>,
  );

afterEach(() => {
  vi.restoreAllMocks();
});

it("shows the agent CLIs first, then a tab per provider category", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => new Response(JSON.stringify(
    requestUrl(input) === "/api/runs/cli-status" ? [
      { cli: "claude", enabled: true, installed: true, configured: true, path: "/bin/claude" },
      { cli: "opencode", enabled: true, installed: true, configured: false, path: "/bin/opencode" },
      { cli: "pi", enabled: true, installed: false, configured: false, path: null },
      { cli: "codex", enabled: true, installed: true, configured: true, path: "/bin/codex" },
    ] : requestUrl(input) === "/api/providers" ? categories : [],
  )));
  wrap();
  expect(screen.getByRole("tablist", { name: "Integrations" })).toBeInTheDocument();
  expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["CLIs", "Documentation", "Tasks", "Code"]);
  expect(screen.getByRole("tab", { name: "CLIs" })).toHaveAttribute("aria-selected", "true");
  const cliPanel = screen.getByRole("tabpanel", { name: "CLIs" });
  const cards = await within(cliPanel).findAllByRole("article");
  expect(cards.map((card) => card.getAttribute("aria-label"))).toEqual(["Claude Code", "opencode", "pi", "Codex"]);
  expect(within(cards[0]!).getByRole("img", { name: "Claude" })).toBeInTheDocument();
  expect(within(cards[0]!).getByText("Ready")).toBeInTheDocument();
  expect(within(cards[1]!).getByText("Needs setup")).toBeInTheDocument();
  fireEvent.click(within(cards[1]!).getByRole("button", { name: "Check again" }));
  await waitFor(() => expect(fetchMock.mock.calls.filter(([input]) => requestUrl(input) === "/api/runs/cli-status")).toHaveLength(2));
  for (const [tab, item] of [["Code", "GitLab"], ["Documentation", "Notion docs"], ["Tasks", "Notion tasks"]] as const) {
    fireEvent.click(screen.getByRole("tab", { name: tab }));
    const panel = screen.getByRole("tabpanel", { name: tab });
    expect(await within(panel).findByRole("article")).toHaveTextContent(item);
  }
});

it("shows why providers could not be loaded on each provider tab, and no cards", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
    requestUrl(input) === "/api/providers"
      ? new Response(JSON.stringify({ detail: "Platform offline" }), { status: 503 })
      : new Response(JSON.stringify([])),
  );
  wrap();
  fireEvent.click(screen.getByRole("tab", { name: "Code" }));
  const panel = screen.getByRole("tabpanel", { name: "Code" });
  expect(await within(panel).findByRole("alert")).toHaveTextContent("Platform offline");
  expect(within(panel).queryByRole("article")).toBeNull();
});

it("leaves a provider tab empty when the platform lists no such category", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
    new Response(JSON.stringify(requestUrl(input) === "/api/providers" ? [categories[0]] : [])),
  );
  wrap();
  fireEvent.click(screen.getByRole("tab", { name: "Code" }));
  expect(await within(screen.getByRole("tabpanel", { name: "Code" })).findByRole("article")).toHaveTextContent("GitLab");
  fireEvent.click(screen.getByRole("tab", { name: "Tasks" }));
  const tasks = screen.getByRole("tabpanel", { name: "Tasks" });
  expect(within(tasks).queryByRole("article")).toBeNull();
  expect(within(tasks).queryByRole("alert")).toBeNull();
});
