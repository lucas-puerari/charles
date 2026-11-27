import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";

import type { ProjectOut } from "@/lib/api";
import { mockFetch } from "@/test-utils/fetch";

import ProjectsPage from "./page";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: vi.fn() }) }));

const APP: ProjectOut = {
  path: "/w/app",
  name: "app",
  kind: "main",
  main: null,
  remote: null,
  branch: "main",
  in_workspace: true,
  sessions: 2,
  running: 0,
  needs_you: 0,
  last_activity: null,
  cost: 0,
};

const wrap = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ProjectsPage />
    </QueryClientProvider>,
  );

afterEach(() => {
  vi.restoreAllMocks();
  push.mockReset();
});

describe("Projects page", () => {
  it("puts repositories, worktrees and other folders in a table each, and opens a project's sessions", async () => {
    const feat: ProjectOut = { ...APP, path: "/w/app-feat", name: "app-feat", kind: "worktree", main: "/w/app" };
    const root: ProjectOut = { ...APP, path: "/w", name: "w", kind: "workspace" };
    const gone: ProjectOut = { ...APP, path: "/old", name: "old", kind: null };
    mockFetch((url) => (url === "/api/projects?days=30" ? [root, APP, feat, gone] : []));
    wrap();
    const table = async (name: string) => within(await screen.findByRole("table", { name })).getAllByRole("row").length - 1;
    expect(await table("Repositories")).toBe(1);
    expect(await table("Worktrees")).toBe(1);
    expect(await table("Folders")).toBe(2);
    expect(screen.getByRole("heading", { name: "Other folders" })).toBeInTheDocument();
    fireEvent.click(screen.getByText("app"));
    expect(push).toHaveBeenCalledWith("/sessions?project=%2Fw%2Fapp");
  });

  it("leaves out the worktrees and other folders when there are none", async () => {
    mockFetch((url) => (url === "/api/projects?days=30" ? [APP] : []));
    wrap();
    expect(await screen.findByRole("table", { name: "Repositories" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Worktrees" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Other folders" })).toBeNull();
  });

  it("points to the workspace folders when there are no projects", async () => {
    mockFetch(() => []);
    wrap();
    expect(await screen.findByRole("link", { name: "Preferences" })).toHaveAttribute("href", "/preferences");
  });

  it("says why the projects could not be loaded", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Database locked" }), { status: 500 }));
    wrap();
    expect(await screen.findByRole("alert")).toHaveTextContent("Database locked");
  });
});
