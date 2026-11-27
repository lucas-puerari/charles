import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import SettingsPage from "./page";
import { requestUrl } from "@/test-utils/fetch";

vi.mock("@/components/WorkspaceSettings", () => ({ WorkspaceSettings: () => <div>Workspace card</div> }));
vi.mock("@/components/TerminalSettings", () => ({ TerminalSettings: () => <div>Terminal card</div> }));
vi.mock("@/components/GitSettings", () => ({ GitSettings: () => <div>Git card</div> }));
vi.mock("@/components/EditorSettings", () => ({ EditorSettings: () => <div>Editor card</div> }));
vi.mock("@/components/ProfileSettings", () => ({ ProfileSettings: () => <input aria-label="Profile draft" /> }));
vi.mock("@/components/ProviderCard", () => ({ ProviderCard: ({ p }: { p: { name: string } }) => <article>{p.name}</article> }));

const categories = [
  { key: "code_host", label: "Code", providers: [{ kind: "gitlab", name: "GitLab" }] },
  { key: "tasks", label: "Tasks", providers: [{ kind: "notion_tasks", name: "Notion tasks" }] },
  { key: "docs", label: "Documentation", providers: [{ kind: "notion_docs", name: "Notion docs" }] },
];

afterEach(() => {
  vi.restoreAllMocks();
});

it("shows User, App, System, CLIs and separate provider tabs, keeping drafts when switching", async () => {
  const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => new Response(JSON.stringify(
    requestUrl(input) === "/api/runs/cli-status" ? [
      { cli: "claude", enabled: true, installed: true, configured: true, path: "/bin/claude" },
      { cli: "opencode", enabled: true, installed: true, configured: false, path: "/bin/opencode" },
      { cli: "pi", enabled: true, installed: false, configured: false, path: null },
      { cli: "codex", enabled: true, installed: true, configured: true, path: "/bin/codex" },
    ] : requestUrl(input) === "/api/providers" ? categories : [],
  )));
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <SettingsPage />
  </QueryClientProvider>);
  expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
    "User", "App", "System", "CLIs", "Documentation", "Tasks", "Code",
  ]);
  expect(screen.getByRole("tab", { name: "User" })).toHaveAttribute("aria-selected", "true");
  fireEvent.change(screen.getByRole("textbox", { name: "Profile draft" }), { target: { value: "Ada" } });
  fireEvent.click(screen.getByRole("tab", { name: "System" }));
  expect(screen.getByText("Workspace card")).toBeVisible();
  expect(screen.getByText("Terminal card")).toBeVisible();
  expect(screen.getByText("Git card")).toBeVisible();
  expect(screen.getByText("Editor card")).toBeVisible();
  expect(screen.queryByRole("textbox", { name: "Profile draft" })).toBeNull();
  fireEvent.click(screen.getByRole("tab", { name: "CLIs" }));
  const cliPanel = screen.getByRole("tabpanel", { name: "CLIs" });
  const cards = await within(cliPanel).findAllByRole("article");
  expect(cards.map((card) => card.getAttribute("aria-label"))).toEqual(["Claude Code", "opencode", "pi", "Codex"]);
  expect(within(cards[0]!).getByRole("img", { name: "Claude" })).toBeInTheDocument();
  expect(within(cards[1]!).getByRole("img", { name: "opencode" })).toBeInTheDocument();
  expect(within(cards[2]!).getByRole("img", { name: "pi" })).toBeInTheDocument();
  expect(within(cards[3]!).getByRole("img", { name: "Codex" })).toBeInTheDocument();
  expect(within(cards[0]!).getByText("Ready")).toBeInTheDocument();
  expect(within(cards[1]!).getByText("Needs setup")).toBeInTheDocument();
  fireEvent.click(within(cards[1]!).getByRole("button", { name: "Check again" }));
  await waitFor(() => expect(fetchMock.mock.calls.filter(([input]) => requestUrl(input) === "/api/runs/cli-status")).toHaveLength(2));
  for (const [tab, item] of [["Code", "GitLab"], ["Documentation", "Notion docs"], ["Tasks", "Notion tasks"]] as const) {
    fireEvent.click(screen.getByRole("tab", { name: tab }));
    const panel = screen.getByRole("tabpanel", { name: tab });
    expect(within(panel).getByRole("article")).toHaveTextContent(item);
  }
  fireEvent.click(screen.getByRole("tab", { name: "User" }));
  expect(screen.getByRole("textbox", { name: "Profile draft" })).toHaveValue("Ada");
});

it("shows why providers could not be loaded on each provider tab, and no cards", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
    requestUrl(input) === "/api/providers"
      ? new Response(JSON.stringify({ detail: "Platform offline" }), { status: 503 })
      : new Response(JSON.stringify([])),
  );
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <SettingsPage />
  </QueryClientProvider>);
  fireEvent.click(screen.getByRole("tab", { name: "Code" }));
  const panel = screen.getByRole("tabpanel", { name: "Code" });
  expect(await within(panel).findByRole("alert")).toHaveTextContent("Platform offline");
  expect(within(panel).queryByRole("article")).toBeNull();
});

it("leaves a provider tab empty when the platform lists no such category", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
    new Response(JSON.stringify(requestUrl(input) === "/api/providers" ? [categories[0]] : [])),
  );
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <SettingsPage />
  </QueryClientProvider>);
  fireEvent.click(screen.getByRole("tab", { name: "Code" }));
  expect(await within(screen.getByRole("tabpanel", { name: "Code" })).findByRole("article")).toHaveTextContent("GitLab");
  fireEvent.click(screen.getByRole("tab", { name: "Tasks" }));
  const tasks = screen.getByRole("tabpanel", { name: "Tasks" });
  expect(within(tasks).queryByRole("article")).toBeNull();
  expect(within(tasks).queryByRole("alert")).toBeNull();
});
