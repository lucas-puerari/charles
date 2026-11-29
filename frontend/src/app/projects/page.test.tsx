import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";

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
  it("opens a project's sessions", async () => {
    mockFetch((url) => (url === "/api/projects?days=30" ? [APP] : []));
    wrap();
    fireEvent.click(await screen.findByText("app"));
    expect(push).toHaveBeenCalledWith("/sessions?project=%2Fw%2Fapp");
  });

  it("points to the workspace folders when there are no projects", async () => {
    mockFetch(() => []);
    wrap();
    expect(await screen.findByRole("link", { name: "Integrations, Entry point" })).toHaveAttribute("href", "/integrations?tab=system&card=entry-point");
  });

  it("says why the projects could not be loaded", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Database locked" }), { status: 500 }));
    wrap();
    expect(await screen.findByRole("alert")).toHaveTextContent("Database locked");
  });
});
