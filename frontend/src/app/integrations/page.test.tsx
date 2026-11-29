import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import IntegrationsPage from "./page";
import { requestUrl } from "@/test-utils/fetch";

vi.mock("@/components/ProviderCard", () => ({
  ProviderCard: ({ p }: { p: { name: string; kind: string } }) => <article id={p.kind}>{p.name}</article>,
}));

const nav = vi.hoisted(() => ({ search: "", replace: vi.fn() }));
vi.mock("next/navigation", () => ({
  usePathname: () => "/integrations",
  useRouter: () => ({ replace: nav.replace }),
  useSearchParams: () => new URLSearchParams(nav.search),
}));

const categories = [
  { key: "code_host", label: "Code", providers: [{ kind: "gitlab", name: "GitLab", cli: "glab", category: "code_host", enabled: true, active: false, cli_status: { installed: true, authenticated: false } }] },
  { key: "tasks", label: "Tasks", providers: [{ kind: "notion_tasks", name: "Notion tasks", category: "tasks", enabled: false, active: false }] },
  { key: "docs", label: "Documentation", providers: [{ kind: "notion_docs", name: "Notion docs", category: "docs", enabled: true, active: true }] },
];

const CLIS = [
  { cli: "claude", enabled: true, installed: true, configured: true, path: "/bin/claude" },
  { cli: "opencode", enabled: true, installed: true, configured: false, path: "/bin/opencode" },
  { cli: "codex", enabled: false, installed: false, configured: false, path: null },
];

const ready = { installed: true, path: "/bin/x", version: "1", min_version: "1", supported: true, ready: true, terminals: 0 };

/** Every setup endpoint answering, `over` replacing some. */
function mockSetup(over: Record<string, unknown> = {}) {
  const answers: Record<string, unknown> = {
    "/api/runs/cli-status": CLIS,
    "/api/providers": categories,
    "/api/workspace": { folders: ["/w"], repos: [] },
    "/api/terminal": ready,
    "/api/git": ready,
    "/api/editor": { selected: null, ready: false, editors: [] },
    "/api/profile": { name: "Ada", language: "English" },
    ...over,
  };
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const out = answers[requestUrl(input)];
    return out instanceof Response ? out.clone() : new Response(JSON.stringify(out ?? []));
  });
}

const wrap = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <IntegrationsPage />
    </QueryClientProvider>,
  );

afterEach(() => {
  vi.restoreAllMocks();
  nav.search = "";
  nav.replace.mockClear();
});

it("opens on this machine, then the agent CLIs and each provider category, counting what needs setup on each tab", async () => {
  mockSetup();
  wrap();
  expect(screen.getByRole("tablist", { name: "Integrations" })).toBeInTheDocument();
  await waitFor(() =>
    expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["System", "Agent CLIs1", "Documentation", "Tasks", "Code1"]),
  );
  expect(screen.getByRole("tab", { name: /System/ })).toHaveAttribute("aria-selected", "true");
  const system = screen.getByRole("tabpanel", { name: /System/ });
  for (const card of ["Entry point", "Terminal", "Git", "Editor"]) {
    expect(await within(system).findByRole("article", { name: card })).toBeInTheDocument();
  }
  // Switching tab writes it to the URL, which the page then reads.
  fireEvent.click(screen.getByRole("tab", { name: /Code/ }));
  expect(nav.replace).toHaveBeenCalledWith("/integrations?tab=code", { scroll: false });
});

it("lists what needs setup on top, each a link to its tab and card", async () => {
  mockSetup();
  wrap();
  const summary = await screen.findByRole("region", { name: "Needs setup" });
  expect(within(summary).getByLabelText(", 2 to set up")).toBeInTheDocument();
  // Off is a choice (Codex, Notion tasks, no editor): only what is on and unmet is listed, with what is missing.
  expect(within(summary).getAllByRole("link").map((l) => [l.textContent, l.getAttribute("href")])).toEqual([
    ["opencodeNo credentials foundFix", "/integrations?tab=agents&card=opencode"],
    ["Code · GitLabNot logged in to glabFix", "/integrations?tab=code&card=gitlab"],
  ]);
});

it("says what this machine still needs, in a few words each", async () => {
  mockSetup({
    "/api/runs/cli-status": [],
    "/api/providers": [],
    "/api/workspace": { folders: [], repos: [] },
    "/api/terminal": { ...ready, installed: false, ready: false },
    "/api/git": { ...ready, version: "git 2.1", min_version: "2.5", supported: false, ready: false },
    "/api/editor": { selected: "zed", ready: false, editors: [{ key: "zed", name: "Zed", cli: "zed", installed: false, path: null }] },
  });
  wrap();
  const summary = await screen.findByRole("region", { name: "Needs setup" });
  expect(within(summary).getAllByRole("link").map((l) => l.textContent)).toEqual([
    "Entry pointNo workspace folderFix",
    "Terminaltmux not installedFix",
    "Gitgit 2.1: update to 2.5 or laterFix",
    "EditorZed not foundFix",
  ]);
});

it("says so when everything turned on is set up", async () => {
  mockSetup({ "/api/runs/cli-status": [CLIS[0]], "/api/providers": [] });
  wrap();
  expect(await screen.findByRole("status")).toHaveTextContent("Everything turned on is set up.");
});

it("names a single thing to set up, even one on another page", async () => {
  mockSetup({ "/api/runs/cli-status": [], "/api/providers": [], "/api/profile": { name: "", language: "English" } });
  wrap();
  const summary = await screen.findByRole("region", { name: "Needs setup" });
  expect(within(summary).getByRole("link")).toHaveTextContent("ProfileName missingFix");
  expect(within(summary).getByRole("link")).toHaveAttribute("href", "/preferences?card=profile");
});

it("opens the tab and outlines the card a link points to", async () => {
  nav.search = "tab=agents&card=opencode";
  mockSetup();
  wrap();
  expect(screen.getByRole("tab", { name: /Agent CLIs/ })).toHaveAttribute("aria-selected", "true");
  const card = await screen.findByRole("article", { name: "opencode" });
  expect(card).toHaveAttribute("aria-current", "true");
  expect(card.scrollIntoView).toHaveBeenCalled();
  expect(screen.getByRole("article", { name: "Claude Code" })).not.toHaveAttribute("aria-current");
});

it("falls back to the first tab when the URL names none of them", () => {
  nav.search = "tab=nope";
  mockSetup();
  wrap();
  expect(screen.getByRole("tab", { name: /System/ })).toHaveAttribute("aria-selected", "true");
});

it("shows why providers could not be loaded on each provider tab, and no cards", async () => {
  nav.search = "tab=code";
  mockSetup({
    "/api/providers": new Response(JSON.stringify({ detail: "Platform offline" }), { status: 503 }),
    "/api/runs/cli-status": [CLIS[0]],
  });
  wrap();
  const panel = screen.getByRole("tabpanel", { name: /Code/ });
  expect(await within(panel).findByRole("alert")).toHaveTextContent("Platform offline");
  expect(within(panel).queryByRole("article")).toBeNull();
  // What could not be read is never reported as set up.
  expect(await screen.findByRole("status")).toHaveTextContent("Could not check everything");
});

it("leaves a provider tab empty when the platform lists no such category", async () => {
  nav.search = "tab=tasks";
  mockSetup({ "/api/providers": [categories[0]] });
  wrap();
  await waitFor(() => expect(screen.getByRole("tab", { name: /Code/ })).toHaveTextContent("Code1"));
  const tasks = screen.getByRole("tabpanel", { name: /Tasks/ });
  expect(within(tasks).queryByRole("article")).toBeNull();
  expect(within(tasks).queryByRole("alert")).toBeNull();
});
