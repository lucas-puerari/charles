import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { EditorStatus } from "@/lib/api";

import { EditorSettings } from "@/components/EditorSettings";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const editors = [
  { key: "vscode", name: "VS Code", cli: "code", installed: true, path: "/Applications/Visual Studio Code.app" },
  { key: "cursor", name: "Cursor", cli: "cursor", installed: false, path: null },
  { key: "zed", name: "Zed", cli: "zed", installed: false, path: null },
];
const status = (selected: string | null, ready: boolean): EditorStatus => ({ selected, ready, editors });

describe("EditorSettings", () => {
  afterEach(() => vi.restoreAllMocks());

  it("is off with none picked, lists only the editors found, and picks one", async () => {
    const calls = mockFetch((_url, init) => (init?.method === "PUT" ? status("vscode", true) : status(null, false)));
    wrap(<EditorSettings />);
    expect(await screen.findByText("Off")).toBeInTheDocument();
    fireEvent.mouseOver(screen.getByText("VS Code installed"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent("/Applications/Visual Studio Code.app");
    expect(screen.queryByText(/not found/)).not.toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Open folders in" }));
    const options = within(screen.getByRole("listbox"));
    expect(options.queryByRole("option", { name: /Zed|Cursor/ })).not.toBeInTheDocument();
    fireEvent.click(options.getByRole("option", { name: "VS Code" }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/api/editor", method: "PUT", body: { editor: "vscode" } }));
    expect(await screen.findByText("Folders open in VS Code")).toBeInTheDocument();
    expect(screen.getByText("Ready")).toBeInTheDocument();
  });

  it("needs setup when the editor picked is gone, and turns it off", async () => {
    const calls = mockFetch((_url, init) => (init?.method === "PUT" ? status(null, false) : status("zed", false)));
    wrap(<EditorSettings />);
    expect(await screen.findByText("Needs setup")).toBeInTheDocument();
    expect(screen.getByText(/Zed not found/)).toHaveTextContent("Zed not found: install it, or put zed on the PATH");
    expect(screen.queryByText(/Cursor not found/)).not.toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Open folders in" }));
    expect(screen.getByRole("option", { name: "Zed (not installed)" })).not.toHaveAttribute("aria-disabled");
    fireEvent.click(screen.getByRole("option", { name: "None" }));
    await waitFor(() => expect(calls.at(-1)?.body).toEqual({ editor: null }));
    expect(await screen.findByText("Folders no longer open in an editor")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "GET")).toHaveLength(2));
  });

  it("says no editor is found when none is installed", async () => {
    mockFetch(() => ({ selected: null, ready: false, editors: editors.map((e) => ({ ...e, installed: false, path: null })) }));
    wrap(<EditorSettings />);
    expect(await screen.findByText("No editor found: install VS Code, Cursor, Zed")).toBeInTheDocument();
  });

  it("shows why the editors cannot be read", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Database unavailable" }), { status: 503 }));
    wrap(<EditorSettings />);
    expect(await screen.findByText("Database unavailable")).toBeInTheDocument();
  });
});
