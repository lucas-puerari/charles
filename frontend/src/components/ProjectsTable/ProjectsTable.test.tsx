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
const GONE = project({ path: "/old/tool", name: "tool", kind: "missing", remote: null, branch: null, in_workspace: false });
const ROOT = project({ path: "/w", name: "w", kind: "workspace", remote: null, branch: null, sessions: 9 });

const rows = () =>
  within(screen.getByRole("table"))
    .getAllByRole("row")
    .slice(1)
    .map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));

describe("ProjectsTable", () => {
  it("says whether each project is a main checkout or a worktree, and whose, in the order given", () => {
    render(<ProjectsTable projects={[APP, FEAT, GONE]} days={30} now={NOW} />);
    // Main checkouts first; the rest is a filter away.
    expect(rows().map((r) => r[0])).toEqual(["app"]);
    expect(screen.getByRole("combobox", { name: /Type/ })).toHaveTextContent("Main");
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(rows()).toEqual([
      ["app", "Main", "main", "1", "1", "3", "2h ago", "$2.50"],
      ["app-featof app", "Worktree", "feat/login", "0", "0", "1", "-", "-"],
      ["tooloutside the workspace", "Missing", "-", "1", "1", "3", "2h ago", "$2.50"],
    ]);
    expect(screen.getByRole("columnheader", { name: /Cost \(30d\)/ })).toBeInTheDocument();
    expect(screen.getByText("app-feat")).toHaveAttribute("title", "/w/app-feat");
  });

  it("sorts by every column", () => {
    render(<ProjectsTable projects={[APP, FEAT, GONE]} days={30} />);
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    const first = () => rows().map((r) => r[0]?.split(/of |outside/)[0]);
    const cases: [string, string[]][] = [
      ["Project", ["app", "app-feat", "tool"]],
      ["Type", ["app", "tool", "app-feat"]], // Main, Missing, Worktree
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
  });

  it("filters by type, searches and opens a project's sessions", async () => {
    const onOpen = vi.fn();
    render(<ProjectsTable projects={[APP, FEAT, GONE]} days={30} onOpen={onOpen} />);
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Type/ }));
    fireEvent.click(await screen.findByRole("option", { name: "Worktree" }));
    expect(rows().map((r) => r[0])).toEqual(["app-featof app"]);
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Search" }), { target: { value: "login" } });
    expect(rows().map((r) => r[0])).toEqual(["app-featof app"]);
    fireEvent.click(screen.getByText("app-feat"));
    expect(onOpen).toHaveBeenCalledWith(FEAT);
  });

  it("offers only the types there are, and shows the empty text", () => {
    const { unmount } = render(<ProjectsTable projects={[APP]} days={7} />);
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Type/ }));
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Any", "Main"]);
    unmount();
    render(<ProjectsTable projects={[]} days={7} empty="Add folders" />);
    expect(screen.getByText("Add folders")).toBeInTheDocument();
  });

  it("tells projects with the same name apart by remote, else by path", () => {
    const other = project({ path: "/x/app", remote: null });
    render(<ProjectsTable projects={[APP, other]} days={30} />);
    expect(screen.getByText("grp/app")).toBeInTheDocument();
    expect(screen.getByText("x/app")).toBeInTheDocument();
  });

  it("names a workspace folder and a folder that is no checkout", () => {
    const notes = project({ path: "/w/notes", name: "notes", kind: "folder", remote: null, branch: null });
    render(<ProjectsTable projects={[ROOT, notes]} days={30} />);
    expect(rows().map((r) => r.slice(0, 3))).toEqual([
      ["w", "Workspace", "-"],
      ["notes", "Folder", "-"],
    ]);
  });

  it("describes a worktree whose main checkout is unknown", () => {
    expect(projectDetail({ ...FEAT, main: null }, false)).toBe("of an unknown repository");
    expect(projectDetail(APP, false)).toBe("");
    expect(projectDetail({ ...FEAT, main: "/" }, false)).toBe("of /");
  });
});
