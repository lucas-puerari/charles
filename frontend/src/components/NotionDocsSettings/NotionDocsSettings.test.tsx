import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { NotionDocsSettings } from "@/components/NotionDocsSettings";
import { mockFetch } from "@/test-utils/fetch";
import { provider } from "@/test-utils/providers";
import { wrap } from "@/test-utils/render";

const PAGES = [
  { id: "p1-1111", title: "Engineering", url: "https://notion.so/p1" },
  { id: "p2-2222", title: "Untitled", url: "https://notion.so/p2" },
];

const field = () => screen.getByRole("combobox", { name: "Documentation root page" });

const renderSettings = (config: Record<string, unknown> = {}) => {
  const onSave = vi.fn();
  wrap(<NotionDocsSettings provider={provider({ kind: "notion_docs", config })} onSave={onSave} />);
  return onSave;
};

describe("NotionDocsSettings", () => {
  afterEach(() => vi.restoreAllMocks());

  it("searches pages by title as you type and saves the one picked", async () => {
    const calls = mockFetch((url) => (url.endsWith("q=") ? PAGES : PAGES.slice(0, 1)));
    const onSave = renderSettings();
    expect(field()).toHaveAttribute("placeholder", "Search pages");
    fireEvent.change(field(), { target: { value: "eng doc" } });
    await waitFor(() => expect(calls.map((c) => c.url)).toContain("/api/providers/notion/pages?q=eng%20doc"));
    const list = within(await screen.findByRole("listbox"));
    // The server already filtered: every page it returns is offered.
    await waitFor(() => expect(list.getAllByRole("option")).toHaveLength(1));
    fireEvent.click(list.getByRole("option", { name: /Engineering\s*p11111/ }));
    expect(onSave).toHaveBeenCalledWith({
      root_page_id: "p1-1111",
      root_page_title: "Engineering",
      root_page_url: "https://notion.so/p1",
    });
  });

  it("shows the saved root page and clears it", async () => {
    const calls = mockFetch(() => PAGES);
    const onSave = renderSettings({ root_page_id: "p1-1111", root_page_title: "Engineering", root_page_url: "https://notion.so/p1" });
    expect(field()).toHaveValue("Engineering");
    fireEvent.click(screen.getByTitle("Clear"));
    expect(onSave).toHaveBeenCalledWith({ root_page_id: "", root_page_title: "", root_page_url: "" });
    // Clearing is not a search.
    expect(calls.map((c) => c.url)).toEqual(["/api/providers/notion/pages?q="]);
  });

  it("marks the saved root page in the list", async () => {
    mockFetch(() => PAGES);
    renderSettings({ root_page_id: "p1-1111", root_page_title: "Engineering", root_page_url: "https://notion.so/p1" });
    fireEvent.mouseDown(field());
    const list = within(await screen.findByRole("listbox"));
    await waitFor(() => expect(list.getAllByRole("option")).toHaveLength(2));
    expect(list.getByRole("option", { name: /Engineering/ })).toHaveAttribute("aria-selected", "true");
    expect(list.getByRole("option", { name: /Untitled/ })).toHaveAttribute("aria-selected", "false");
  });

  it("shows a saved page without a stored title as empty rather than failing", () => {
    mockFetch(() => PAGES);
    renderSettings({ root_page_id: "p9" });
    expect(field()).toHaveValue("");
  });
});
