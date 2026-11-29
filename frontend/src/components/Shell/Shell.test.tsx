import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { renderToString } from "react-dom/server";

import { Providers } from "@/components/Providers";
import { PageActions, Shell, isActive } from "@/components/Shell";
import { mockFetch, requestUrl } from "@/test-utils/fetch";
import { proposal } from "@/test-utils/proposals";

const nav = vi.hoisted(() => ({ pathname: "/sessions/" }));
vi.mock("next/navigation", () => ({ usePathname: () => nav.pathname }));
// The setup states have tests of their own: here only what the menu does with them.
const setup = vi.hoisted(() => ({ items: [] as { card: string; title: string; page: string; state: string }[] }));
vi.mock("@/lib/setup", async (original) => ({
  ...(await original<typeof import("@/lib/setup")>()),
  useSetupItems: () => ({ items: setup.items, loaded: true }),
}));

describe("Shell", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    nav.pathname = "/sessions/";
    setup.items = [];
  });

  it("counts in orange what needs setup next to its page, apart from the work counters", async () => {
    setup.items = [
      { card: "git", title: "Git", page: "integrations", state: "missing" },
      { card: "codex", title: "Codex", page: "integrations", state: "missing" },
      { card: "pi", title: "pi", page: "integrations", state: "off" },
      { card: "profile", title: "Profile", page: "preferences", state: "ready" },
    ];
    mockFetch(() => ({ items: [], sessions: [], total: 0 }));
    render(
      <Providers>
        <Shell>
          <p>content</p>
        </Shell>
      </Providers>,
    );
    const main = screen.getAllByRole("navigation", { name: "Main" })[0]!;
    expect(within(main).getByRole("link", { name: /Integrations/ })).toHaveTextContent("Integrations2");
    expect(within(main).getByLabelText(", 2 to set up")).toBeInTheDocument();
    expect(within(main).getByRole("link", { name: /Preferences/ })).toHaveTextContent(/^Preferences$/);
    // Collapsed, the orange count moves to the icon's corner.
    fireEvent.click(screen.getByRole("button", { name: "Collapse menu" }));
    await waitFor(() => expect(within(main).getAllByText("2").length).toBeGreaterThan(1));
    // The menu remembers being collapsed: open it again for the next cases.
    fireEvent.click(screen.getByRole("button", { name: "Expand menu" }));
  });

  it("shows a sidebar with the active section, its title and counts", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = requestUrl(input);
      const body = url.startsWith("/api/inbox")
        ? { items: [{ id: 1, kind: "review_requested", work: "reviewer", payload: {} }, { id: 2, kind: "checks_failed", work: "author", payload: {} }, { id: 5, kind: "review_requested", work: "reviewer", payload: { bot: true } }, { id: 7, kind: "notion_task", work: "task", payload: {} }], sessions: [{ id: 3, status: "idle" }, { id: 6, status: "running" }] }
        : { items: [{ activity: "online" }, { activity: "online" }, { activity: "online" }, { activity: "online" }, { activity: "offline" }], total: 5 };
      return new Response(JSON.stringify(body), { status: 200 });
    });
    render(
      <Providers>
        <Shell>
          <p>content</p>
        </Shell>
      </Providers>,
    );
    expect(screen.getByText("content")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Sessions" })).toBeInTheDocument();
    const main = screen.getAllByRole("navigation", { name: "Main" })[0]!;
    expect(within(main).getByRole("link", { name: /Sessions/ })).toHaveAttribute("aria-current", "page");
    expect(within(main).getByRole("link", { name: /Home/ })).not.toHaveAttribute("aria-current");
    const groups = within(main).getAllByRole("list").filter((l) => l.getAttribute("aria-label"));
    expect(groups.map((g) => [g.getAttribute("aria-label"), within(g).getAllByRole("link").map((l) => l.textContent)])).toEqual([
      ["Work", ["Home", "Sessions", "Projects", "Analytics"]],
      ["Automation", ["Prompts", "Agents", "Schedules"]],
      ["Setup", ["Integrations", "Preferences"]],
    ]);
    // Each section shows its title, and nothing draws a line between them.
    expect(groups.map((g) => g.firstElementChild?.textContent)).toEqual(["Work", "Automation", "Setup"]);
    expect(main.querySelector("hr, .MuiDivider-root")).toBeNull();
    // inbox: 3 triage items (bots included, the task is not) + 1 session waiting (the working one is not counted) = 4; running sessions = 4
    await waitFor(() => expect(within(main).getAllByText("4")).toHaveLength(2));
    expect(screen.queryByRole("button", { name: "New task" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    const mobile = screen.getAllByRole("navigation", { name: "Main" });
    fireEvent.click(within(mobile.at(-1)!).getByRole("link", { name: /Preferences/ }));
  });

  it("counts open decisions once per item and falls back to the app name off the menu", async () => {
    nav.pathname = "/unknown";
    mockFetch((url) => {
      if (url.startsWith("/api/inbox"))
        return { items: [{ id: 1, kind: "review_requested", payload: { ref: "g/app!60" } }], sessions: [] };
      if (url.startsWith("/api/proposals"))
        return [
          proposal({ id: 1 }), // on the item already counted: adds nothing
          proposal({ id: 2, ref: "g/app!61" }), // a new decision: counts
          proposal({ id: 3, ref: "g/app!62", status: "answered" }), // already answered: does not count
        ];
      return { items: [], total: 0 };
    });
    render(
      <Providers>
        <Shell>
          <p>content</p>
        </Shell>
      </Providers>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Charles" })).toBeInTheDocument();
    const main = screen.getAllByRole("navigation", { name: "Main" })[0]!;
    // 1 triage item + 1 open decision on another item = 2.
    await waitFor(() => expect(within(main).getByRole("link", { name: /Home/ })).toHaveTextContent("2"));
    expect(within(main).getByRole("link", { name: /Home/ })).not.toHaveAttribute("aria-current");
  });

  it("closes the mobile menu with Escape", async () => {
    mockFetch(() => ({ items: [], sessions: [], total: 0 }));
    render(
      <Providers>
        <Shell>
          <p>content</p>
        </Shell>
      </Providers>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    // The open menu is modal: the page behind it is hidden from assistive tech.
    await waitFor(() => expect(screen.queryByRole("button", { name: "Open menu" })).toBeNull());
    fireEvent.keyDown(screen.getByRole("navigation", { name: "Main" }), { key: "Escape" });
    expect(await screen.findByRole("button", { name: "Open menu" })).toBeInTheDocument();
  });

  it("collapses the desktop sidebar to icons and remembers it", async () => {
    localStorage.clear();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      new Response(JSON.stringify(requestUrl(input).startsWith("/api/inbox") ? { items: [], sessions: [] } : { items: [], total: 0 }), { status: 200 }),
    );
    const view = () => (
      <Providers>
        <Shell>
          <p>content</p>
        </Shell>
      </Providers>
    );
    const { unmount } = render(view());
    const desktop = () => {
      const navs = screen.getAllByRole("navigation", { name: "Main" });
      return navs.at(-1)!;
    };
    expect(within(desktop()).getByText("Agents")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Collapse menu" }));
    // Labels only fade out, so nothing moves while the column narrows; the links keep their names.
    expect(within(desktop()).getByRole("link", { name: "Agents" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Expand menu" })).toHaveAttribute("aria-expanded", "false");

    unmount();
    render(view());
    await waitFor(() => expect(screen.getByRole("button", { name: "Expand menu" })).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Expand menu" }));
    expect(within(desktop()).getByText("Agents")).toBeInTheDocument();
    expect(JSON.parse(localStorage.getItem("charles.sidebar") ?? "{}")).toEqual({ collapsed: false });
  });

  it("shows the provider status on Home and announces one item that needs you", async () => {
    nav.pathname = "/";
    mockFetch((url) => {
      if (url.startsWith("/api/inbox")) return { items: [{ id: 1, kind: "review_requested", work: "reviewer", payload: {} }], sessions: [] };
      if (url === "/api/providers") return [{ key: "code", label: "Code", providers: [{ kind: "gitlab", name: "GitLab", brand: "gitlab", category: "code_host", active: true, poll_seconds: 60, last_sync_at: null, last_error: null }] }];
      return url.startsWith("/api/proposals") ? [] : { items: [], total: 0 };
    });
    render(
      <Providers>
        <Shell>
          <p>content</p>
        </Shell>
      </Providers>,
    );
    expect(await screen.findByText("1 item needs you")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /^Code · GitLab/ })).toBeInTheDocument();
  });

  it("renders the sidebar expanded on the server, where there is no saved choice", () => {
    localStorage.setItem("charles.sidebar", JSON.stringify({ collapsed: true }));
    const html = renderToString(
      <Providers>
        <Shell>
          <p>content</p>
        </Shell>
      </Providers>,
    );
    expect(html).toContain("Collapse menu"); // not "Expand menu": the server never reads the browser's choice
    localStorage.clear();
  });

  it("puts a page's actions on the title row, and in place outside a Shell", async () => {
    mockFetch(() => ({ items: [], sessions: [] }));
    render(
      <Providers>
        <Shell>
          <PageActions>
            <button type="button">Act</button>
          </PageActions>
        </Shell>
      </Providers>,
    );
    const row = screen.getByRole("heading", { name: "Sessions" }).parentElement!;
    expect(await within(row).findByRole("button", { name: "Act" })).toBeInTheDocument();

    render(
      <PageActions>
        <button type="button">Alone</button>
      </PageActions>,
    );
    expect(screen.getByRole("button", { name: "Alone" })).toBeInTheDocument();
  });

  it("matches routes", () => {
    expect(isActive("/", "/")).toBe(true);
    expect(isActive("/sessions", "/")).toBe(false);
    expect(isActive("/preferences/", "/preferences")).toBe(true);
    expect(isActive("/sessions/x", "/sessions")).toBe(true);
    expect(isActive("/", "/sessions")).toBe(false);
  });
});
