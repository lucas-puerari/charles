import { fireEvent, screen, waitFor } from "@testing-library/react";

import { WorkspaceSettings } from "@/components/WorkspaceSettings";
import { wrap } from "@/test-utils/render";
import { requestBody, requestUrl } from "@/test-utils/fetch";

const HOME = "/Users/me";

function mockApi(initial: string[]) {
  let folders = initial;
  const puts: string[][] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = requestUrl(input);
    let body: unknown;
    if (url === "/api/workspace" && init?.method === "PUT") {
      folders = (requestBody(init) as { folders: string[] }).folders;
      puts.push(folders);
    }
    if (url === "/api/workspace") {
      body = { folders, repos: folders.map((f) => ({ path: `${f}/app`, name: "app", remote: "g/app", worktree: false })) };
    } else if (url.startsWith("/api/workspace/browse")) {
      const path = decodeURIComponent(url.split("path=")[1]!);
      body =
        path === "~" || path === HOME
          ? { path: HOME, parent: null, dirs: ["Projects"], is_repo: false }
          : { path: `${HOME}/Projects`, parent: HOME, dirs: [], is_repo: false };
    }
    return new Response(JSON.stringify(body), { status: 200 });
  });
  return puts;
}

function renderBlock() {
  wrap(<WorkspaceSettings />);
}

describe("WorkspaceSettings", () => {
  afterEach(() => vi.restoreAllMocks());

  it("adds a folder picked in the folder browser", async () => {
    const puts = mockApi([]);
    renderBlock();
    expect(await screen.findByText(/Add at least one folder/)).toBeInTheDocument();
    expect(screen.getByText("Needs setup")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Add folder" }));
    fireEvent.click(await screen.findByRole("button", { name: "Projects" }));
    expect(await screen.findByText("No sub-folders.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Parent folder" }));
    fireEvent.click(await screen.findByRole("button", { name: "Projects" }));
    await screen.findByText("No sub-folders.");
    fireEvent.click(screen.getByRole("button", { name: "Use this folder" }));
    await waitFor(() => expect(puts).toEqual([[`${HOME}/Projects`]]));
    expect(await screen.findByText("1 repositories")).toBeInTheDocument(); // per folder
    expect(screen.getByText("1 repositories in 1 folder")).toBeInTheDocument(); // the total, as the card's check
    expect(screen.getByText("Ready")).toBeInTheDocument();
  });

  it("removes a folder and can cancel the picker", async () => {
    const puts = mockApi([`${HOME}/a`, `${HOME}/b`]);
    renderBlock();
    fireEvent.click(await screen.findByRole("button", { name: `Remove ${HOME}/a` }));
    await waitFor(() => expect(puts).toEqual([[`${HOME}/b`]]));
    fireEvent.click(screen.getByRole("button", { name: "Add folder" }));
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByText("Choose a workspace folder")).toBeNull());
  });

  it("shows why a folder cannot be browsed", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      requestUrl(input) === "/api/workspace"
        ? new Response(JSON.stringify({ folders: [], repos: [] }), { status: 200 })
        : new Response(JSON.stringify({ detail: "Permission denied" }), { status: 403 }),
    );
    renderBlock();
    fireEvent.click(await screen.findByRole("button", { name: "Add folder" }));
    expect(await screen.findByText("Permission denied")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Use this folder" })).toBeDisabled();
  });

  it("shows why the folders could not be loaded", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () => new Response(JSON.stringify({ detail: "Database locked" }), { status: 500 }));
    renderBlock();
    expect(await screen.findByRole("alert")).toHaveTextContent("Database locked");
  });

  it("shows why the folders could not be saved", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) =>
      init?.method === "PUT"
        ? new Response(JSON.stringify({ detail: "Not a folder" }), { status: 400 })
        : new Response(JSON.stringify({ folders: [`${HOME}/a`], repos: [] }), { status: 200 }),
    );
    renderBlock();
    fireEvent.click(await screen.findByRole("button", { name: `Remove ${HOME}/a` }));
    expect(await screen.findByText("Not a folder")).toBeInTheDocument();
    expect(screen.getByText(`${HOME}/a`)).toBeInTheDocument();
  });
});
