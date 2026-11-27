import { fireEvent, render, screen, within } from "@testing-library/react";

import { ProjectsTable, projectDetail } from "@/components/ProjectsTable";
import type { ProjectOut } from "@/lib/api";

const NOW = new Date("2026-11-27T12:00:00Z");

const project = (p: Partial<ProjectOut> = {}): ProjectOut => ({
  path: "/w/app",
  name: "app",
  kind: "main",
  main: null,
  remote: "grp/app",
  branch: "main",
  in_workspace: true,
  sessions: 3,
  running: 1,
  needs_you: 1,
  last_activity: "2026-11-27T10:00:00Z",
  cost: 2.5,
  ...p,
});

const APP = project();
const FEAT = project({
  path: "/w/app-feat",
  name: "app-feat",
  kind: "worktree",
  main: "/w/app",
  branch: "feat/login",
  sessions: 1,
  running: 0,
  needs_you: 0,
  last_activity: null,
  cost: 0,
});
const GONE = project({ path: "/old/tool", name: "tool", kind: null, remote: null, branch: null, in_workspace: false });
const ROOT = project({ path: "/w", name: "w", kind: "workspace", remote: null, branch: null, sessions: 9 });

const rows = () =>
  within(screen.getAllByRole("table")[0]!)
    .getAllByRole("row")
    .slice(1)
    .map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));

describe("ProjectsTable", () => {
  it("lists repositories with their branch, and worktrees with whose they are", () => {
    const { unmount } = render(<ProjectsTable projects={[APP]} days={30} items="repositories" now={NOW} />);
    expect(screen.getByRole("table", { name: "Repositories" })).toBeInTheDocument();
    expect(rows()).toEqual([["app", "main", "1", "1", "3", "2h ago", "$2.50"]]);
    expect(screen.getByRole("columnheader", { name: /Cost \(30d\)/ })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /Type/ })).toBeNull();
    unmount();
    render(<ProjectsTable projects={[FEAT]} days={30} items="worktrees" now={NOW} />);
    expect(rows()).toEqual([["app-featof app", "feat/login", "0", "0", "1", "-", "-"]]);
    expect(screen.getByText("app-feat")).toHaveAttribute("title", "/w/app-feat");
  });

  it("says which kind of folder each one is instead of a branch, and filters by it", async () => {
    render(<ProjectsTable projects={[ROOT, GONE]} days={30} items="folders" now={NOW} folders />);
    expect(rows().map((r) => r.slice(0, 2))).toEqual([
      ["w", "Workspace"],
      ["tooloutside the workspace", "Not a checkout"],
    ]);
    expect(screen.queryByRole("columnheader", { name: /Branch/ })).toBeNull();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Type/ }));
    fireEvent.click(await screen.findByRole("option", { name: "Not a checkout" }));
    expect(rows().map((r) => r[1])).toEqual(["Not a checkout"]);
  });

  it("has no Type filter with one kind of folder, nor among checkouts", () => {
    const { unmount } = render(<ProjectsTable projects={[ROOT]} days={30} items="folders" folders />);
    expect(screen.queryByRole("combobox", { name: /Type/ })).toBeNull();
    unmount();
    render(<ProjectsTable projects={[APP]} days={30} items="repositories" />);
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  it("sorts by every column", () => {
    render(<ProjectsTable projects={[APP, FEAT, GONE]} days={30} items="repositories" />);
    const first = () => rows().map((r) => r[0]?.split(/of |outside/)[0]);
    const cases: [string, string[]][] = [
      ["Project", ["app", "app-feat", "tool"]],
      ["Branch", ["app-feat", "app", "tool"]], // feat/login, main, none last
      ["Running", ["app-feat", "app", "tool"]],
      ["Needs you", ["app-feat", "app", "tool"]],
      ["Sessions", ["app-feat", "app", "tool"]],
      ["Last activity", ["app", "tool", "app-feat"]],
      ["Cost (30d)", ["app-feat", "app", "tool"]],
    ];
    for (const [header, order] of cases) {
      fireEvent.click(screen.getByRole("button", { name: header }));
      expect(first()).toEqual(order);
    }
    render(<ProjectsTable projects={[GONE, ROOT]} days={30} items="folders" folders />);
    fireEvent.click(screen.getByRole("button", { name: "Type" }));
    expect(within(screen.getByRole("table", { name: "Folders" })).getAllByRole("row")[1]).toHaveTextContent("Not a checkout");
  });

  it("searches and opens a project's sessions", () => {
    const onOpen = vi.fn();
    render(<ProjectsTable projects={[APP, FEAT, GONE]} days={30} items="repositories" onOpen={onOpen} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Search" }), { target: { value: "login" } });
    expect(rows().map((r) => r[0])).toEqual(["app-featof app"]);
    fireEvent.click(screen.getByText("app-feat"));
    expect(onOpen).toHaveBeenCalledWith(FEAT);
  });

  it("shows the empty text", () => {
    render(<ProjectsTable projects={[]} days={7} items="repositories" empty="Add folders" />);
    expect(screen.getByText("Add folders")).toBeInTheDocument();
  });

  it("tells projects with the same name apart by remote, else by path", () => {
    const other = project({ path: "/x/app", remote: null });
    render(<ProjectsTable projects={[APP, other]} days={30} items="repositories" />);
    expect(screen.getByText("grp/app")).toBeInTheDocument();
    expect(screen.getByText("x/app")).toBeInTheDocument();
  });

  it("describes a worktree whose main checkout is unknown", () => {
    expect(projectDetail({ ...FEAT, main: null }, false)).toBe("of an unknown repository");
    expect(projectDetail(APP, false)).toBe("");
    expect(projectDetail({ ...FEAT, main: "/" }, false)).toBe("of /");
  });
});
