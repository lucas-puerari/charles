import { fireEvent, screen, within } from "@testing-library/react";

import type { WorkspaceOut } from "@/lib/api";

import { RepoPicker } from "@/components/RepoPicker";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const WORKSPACE: WorkspaceOut = {
  folders: ["/w"],
  repos: [
    { path: "/w/v2", name: "v2", remote: "o/v2", worktree: false, branch: null },
    { path: "/w/local", name: "local", remote: null, worktree: false, branch: null },
    { path: "/w/v2-fix", name: "v2-fix", remote: "o/v2", worktree: true, branch: null },
  ],
};

const field = () => screen.getByRole("combobox", { name: /Repository/ });

describe("RepoPicker", () => {
  afterEach(() => vi.restoreAllMocks());

  it("lists the repositories of the workspace, then their worktrees, and reports the path picked", async () => {
    const calls = mockFetch(() => WORKSPACE);
    const onChange = vi.fn();
    wrap(<RepoPicker value="" onChange={onChange} helperText="Where the session runs" />);
    expect(screen.getByText("Where the session runs")).toBeInTheDocument();
    expect(field()).toBeRequired();
    fireEvent.mouseDown(field());
    const list = within(await screen.findByRole("listbox"));
    expect(list.getByText("Repositories")).toBeInTheDocument();
    expect(list.getByText("Worktrees")).toBeInTheDocument();
    // The remote says where a repository comes from; a local-only one shows its path.
    expect(list.getByRole("option", { name: /v2 o\/v2/ })).toBeInTheDocument();
    expect(list.getByRole("option", { name: /local \/w\/local/ })).toBeInTheDocument();
    fireEvent.click(list.getByRole("option", { name: /v2-fix/ }));
    expect(onChange).toHaveBeenCalledWith("/w/v2-fix");
    expect(calls[0]!.url).toBe("/api/workspace");
  });

  it("shows the chosen repository by path and clears to an empty path", async () => {
    mockFetch(() => WORKSPACE);
    const onChange = vi.fn();
    wrap(<RepoPicker value="/w/v2" onChange={onChange} helperText="" />);
    expect(await screen.findByDisplayValue("/w/v2")).toBeInTheDocument();
    fireEvent.click(screen.getByTitle("Clear"));
    expect(onChange).toHaveBeenCalledWith("");
  });

  it("asks for workspace folders first when there are none", async () => {
    mockFetch(() => ({ folders: [], repos: [] }));
    const onLeave = vi.fn();
    wrap(<RepoPicker value="" onChange={vi.fn()} helperText="" onLeave={onLeave} />);
    expect(await screen.findByText("Choose your workspace folders first: sessions only run inside them.")).toBeInTheDocument();
    expect(screen.queryByRole("combobox")).toBeNull();
    const settings = screen.getByRole("link", { name: "Set up" });
    expect(settings).toHaveAttribute("href", "/integrations?tab=system&card=entry-point");
    // Leaving for the preferences lets the caller close its form; preventDefault only keeps jsdom from navigating.
    settings.addEventListener("click", (e) => e.preventDefault());
    fireEvent.click(settings);
    expect(onLeave).toHaveBeenCalledTimes(1);
  });
});
