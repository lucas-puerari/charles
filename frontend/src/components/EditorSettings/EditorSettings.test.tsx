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

  it("is off with none picked, lists each editor found or missing, and picks an installed one", async () => {
    const calls = mockFetch((_url, init) => (init?.method === "PUT" ? status("vscode", true) : status(null, false)));
    wrap(<EditorSettings />);
    expect(await screen.findByText("Off")).toBeInTheDocument();
    expect(screen.getByText("/Applications/Visual Studio Code.app")).toBeInTheDocument();
    expect(screen.getByText(/Cursor not found/)).toHaveTextContent("Cursor not found: install it, or put cursor on the PATH");
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Open folders in" }));
    const options = within(screen.getByRole("listbox"));
    expect(options.getByRole("option", { name: "Zed (not installed)" })).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(options.getByRole("option", { name: "VS Code" }));
    await waitFor(() => expect(calls.at(-1)).toEqual({ url: "/api/editor", method: "PUT", body: { editor: "vscode" } }));
    expect(await screen.findByText("Folders open in VS Code")).toBeInTheDocument();
    expect(screen.getByText("Ready")).toBeInTheDocument();
  });

  it("needs setup when the editor picked is gone, and turns it off", async () => {
    const calls = mockFetch((_url, init) => (init?.method === "PUT" ? status(null, false) : status("zed", false)));
    wrap(<EditorSettings />);
    expect(await screen.findByText("Needs setup")).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Open folders in" }));
    expect(screen.getByRole("option", { name: "Zed (not installed)" })).not.toHaveAttribute("aria-disabled");
    fireEvent.click(screen.getByRole("option", { name: "None" }));
    await waitFor(() => expect(calls.at(-1)?.body).toEqual({ editor: null }));
    expect(await screen.findByText("Folders no longer open in an editor")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "GET")).toHaveLength(2));
  });

  it("shows why the editors cannot be read", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Database unavailable" }), { status: 503 }));
    wrap(<EditorSettings />);
    expect(await screen.findByText("Database unavailable")).toBeInTheDocument();
  });
});
