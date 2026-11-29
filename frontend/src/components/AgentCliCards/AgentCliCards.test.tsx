import { fireEvent, screen, within, waitFor } from "@testing-library/react";

import type { AgentCliStatus } from "@/lib/api";

import { AgentCliCards } from "@/components/AgentCliCards";
import { mockFetch, requestBody } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const STATUS: AgentCliStatus[] = [
  { cli: "claude", enabled: true, installed: true, configured: true, path: "/usr/local/bin/claude" },
  { cli: "pi", enabled: true, installed: false, configured: false, path: null },
  { cli: "gemini", enabled: true, installed: true, configured: false, path: "/bin/gemini" },
];

describe("AgentCliCards", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows one card per CLI with its installation and credential checks", async () => {
    mockFetch(() => STATUS);
    wrap(<AgentCliCards />);
    expect(await screen.findByText("Claude Code")).toBeInTheDocument();
    fireEvent.mouseOver(within(screen.getByRole("article", { name: "Claude Code" })).getByText("CLI installed"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent("/usr/local/bin/claude");
    expect(screen.getByText("Credentials found")).toBeInTheDocument();
    expect(screen.getAllByText("Ready")).toHaveLength(1);
    expect(screen.getAllByText("Needs setup")).toHaveLength(2);
    expect(screen.getByText(/on the server PATH/)).toHaveTextContent("pi not installed: put it on the server PATH");
    expect(screen.getAllByText(/No credentials found: sign in with/).map((e) => e.textContent)).toEqual([
      "No credentials found: sign in with pi or set an API key",
      "No credentials found: sign in with gemini or set an API key",
    ]);
    // A CLI without a display name keeps its command as title.
    expect(screen.getAllByText("gemini").length).toBeGreaterThan(0);
  });

  it("links each known CLI to its setup guide", async () => {
    mockFetch(() => STATUS);
    wrap(<AgentCliCards />);
    await screen.findByText("Claude Code");
    const links = screen.getAllByRole("link", { name: "Setup guide" });
    // gemini has no known guide, so only claude and pi get one.
    expect(links.map((l) => l.getAttribute("href"))).toEqual([
      "https://code.claude.com/docs/en/setup",
      "https://github.com/badlogic/pi-mono/tree/main/packages/coding-agent",
    ]);
    expect(links[0]).toHaveAttribute("target", "_blank");
  });

  it("checks again on request", async () => {
    const calls = mockFetch(() => STATUS.slice(0, 1));
    wrap(<AgentCliCards />);
    fireEvent.click(await screen.findByRole("button", { name: "Check again" }));
    await waitFor(() => expect(calls.filter((c) => c.url === "/api/runs/cli-status")).toHaveLength(2));
  });

  it("shows why the status could not be read", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Backend down" }), { status: 500 }));
    wrap(<AgentCliCards />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Backend down");
  });
});

describe("AgentCliCards switches", () => {
  afterEach(() => vi.restoreAllMocks());

  it("turns a CLI off: no checks, never probed, and on again", async () => {
    let enabled = true;
    const calls = mockFetch((_url, init) => {
      if (init?.method === "PUT") enabled = (requestBody(init) as { enabled: boolean }).enabled;
      return [enabled ? STATUS[0] : { cli: "claude", enabled: false, installed: false, configured: false, path: null }];
    });
    wrap(<AgentCliCards />);
    fireEvent.click(await screen.findByRole("switch", { name: "Use Claude Code" }));
    expect(await screen.findByText("Off")).toBeInTheDocument();
    expect(screen.getByText("Turned off: Charles never reads its sessions nor starts it.")).toBeInTheDocument();
    expect(screen.queryByText("Credentials found")).not.toBeInTheDocument();
    expect(calls.find((c) => c.method === "PUT")).toMatchObject({ url: "/api/runs/clis/claude", body: { enabled: false } });
    fireEvent.click(screen.getByRole("switch", { name: "Use Claude Code" }));
    expect(await screen.findByText("Credentials found")).toBeInTheDocument();
  });

  it("shows why a switch failed", async () => {
    mockFetch((_url, init) =>
      init?.method === "PUT" ? new Response(JSON.stringify({ detail: "Database unavailable" }), { status: 503 }) : STATUS.slice(0, 1),
    );
    wrap(<AgentCliCards />);
    fireEvent.click(await screen.findByRole("switch", { name: "Use Claude Code" }));
    expect(await screen.findByText("Database unavailable")).toBeInTheDocument();
  });
});
