import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import type { EditorStatus } from "@/lib/api";

import { EditorProvider, LocalPath } from "@/components/LocalPath";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const editors = [
  { key: "vscode", name: "VS Code", cli: "code", installed: true, path: "/Applications/Visual Studio Code.app" },
  { key: "zed", name: "Zed", cli: "zed", installed: false, path: null },
];
const status = (selected: string | null, ready: boolean): EditorStatus => ({ selected, ready, editors });

/** A clickable row around a path, as in the tables: the link must not open it. */
function Row({ path, onOpen }: { path: string | null; onOpen: () => void }) {
  return (
    <div role="row" tabIndex={0} onClick={onOpen} onKeyDown={onOpen}>
      <LocalPath path={path}>v2/frontend</LocalPath>
    </div>
  );
}

describe("LocalPath", () => {
  afterEach(() => vi.restoreAllMocks());

  it("opens the path in the editor picked, without opening the row it sits in", async () => {
    const calls = mockFetch((url) => (url === "/api/editor" ? status("vscode", true) : new Response(null, { status: 204 })));
    const onOpen = vi.fn();
    wrap(<EditorProvider><Row path="/h/v2/frontend" onOpen={onOpen} /></EditorProvider>);
    const link = await screen.findByRole("button", { name: "Open in VS Code: /h/v2/frontend" });
    expect(link).toHaveTextContent("v2/frontend");
    expect(link.tagName).toBe("SPAN"); // never a <button>: it sits inside cards that are buttons
    const opens = () => calls.filter((c) => c.url === "/api/editor/open");
    fireEvent.keyDown(link, { key: "Enter" });
    await waitFor(() => expect(opens()).toHaveLength(1));
    fireEvent.keyDown(link, { key: "Tab" });
    fireEvent.click(link);
    await waitFor(() => expect(opens()).toHaveLength(2));
    expect(opens().at(-1)).toEqual({ url: "/api/editor/open", method: "POST", body: { path: "/h/v2/frontend" } });
    expect(onOpen).not.toHaveBeenCalled();
  });

  it("shows why a path does not open", async () => {
    mockFetch((url) =>
      url === "/api/editor" ? status("vscode", true) : new Response(JSON.stringify({ detail: "/h/gone no longer exists" }), { status: 404 }),
    );
    wrap(<EditorProvider><LocalPath path="/h/gone">gone</LocalPath></EditorProvider>);
    fireEvent.click(await screen.findByRole("button", { name: "Open in VS Code: /h/gone" }));
    expect(await screen.findByText("/h/gone no longer exists")).toBeInTheDocument();
  });

  it("stays plain text with no editor ready, no path, or outside the app", async () => {
    const calls = mockFetch(() => status("zed", false));
    wrap(
      <EditorProvider>
        <span><LocalPath path="/h/a">a</LocalPath></span>
        <span><LocalPath path={null}>-</LocalPath></span>
      </EditorProvider>,
    );
    await waitFor(() => expect(calls).toHaveLength(1));
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText("a")).toBeInTheDocument();
    render(<LocalPath path="/h/b">b</LocalPath>); // no provider: no editor, no request
    expect(screen.getByText("b").tagName).not.toBe("BUTTON");
  });
});
