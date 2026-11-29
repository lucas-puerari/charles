import { fireEvent, screen, waitFor } from "@testing-library/react";

import type { TerminalStatus } from "@/lib/api";

import { TerminalSettings } from "@/components/TerminalSettings";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const READY: TerminalStatus = {
  installed: true,
  path: "/opt/homebrew/bin/tmux",
  version: "tmux 3.5a",
  min_version: "3.2",
  supported: true,
  ready: true,
  terminals: 2,
};

describe("TerminalSettings", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows tmux ready, with its install, version and the sessions in it", async () => {
    mockFetch(() => READY);
    wrap(<TerminalSettings />);
    expect(await screen.findByText("Ready")).toBeInTheDocument();
    fireEvent.mouseOver(screen.getByText("tmux installed"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent("/opt/homebrew/bin/tmux");
    expect(screen.getByText("tmux 3.5a (3.2 or later needed)")).toBeInTheDocument();
    expect(screen.queryByRole("switch")).not.toBeInTheDocument();  // Charles needs it: nothing to turn off
    expect(screen.getByText("2 sessions in the terminal now")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Setup guide" })).toHaveAttribute("target", "_blank");
  });

  it("says what is missing", async () => {
    mockFetch(() => ({ ...READY, installed: false, path: null, version: null, supported: false, ready: false, terminals: 0 }));
    wrap(<TerminalSettings />);
    expect(await screen.findByText("Needs setup")).toBeInTheDocument();
    expect(screen.getByText(/tmux not installed/)).toHaveTextContent("brew install tmux");
    expect(screen.queryByText(/sessions in the terminal/)).not.toBeInTheDocument();
  });

  it("asks for a newer tmux, one session in the terminal", async () => {
    mockFetch(() => ({ ...READY, version: "tmux 3.1c", supported: false, ready: false, terminals: 1 }));
    wrap(<TerminalSettings />);
    expect(await screen.findByText("tmux 3.1c: update to 3.2 or later")).toBeInTheDocument();
    expect(screen.getByText("1 session in the terminal now")).toBeInTheDocument();
  });

  it("names an unreadable version", async () => {
    mockFetch(() => ({ ...READY, version: null, supported: false, ready: false }));
    wrap(<TerminalSettings />);
    expect(await screen.findByText("Unknown version: update to 3.2 or later")).toBeInTheDocument();
  });

  it("names a supported tmux that does not say its version as tmux", async () => {
    mockFetch(() => ({ ...READY, version: null }));
    wrap(<TerminalSettings />);
    expect(await screen.findByText("tmux (3.2 or later needed)")).toBeInTheDocument();
  });

  it("checks again", async () => {
    const calls = mockFetch(() => READY);
    wrap(<TerminalSettings />);
    fireEvent.click(await screen.findByRole("button", { name: "Check again" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "GET")).toHaveLength(2));
  });

  it("shows why the status could not be read", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Backend down" }), { status: 500 }));
    wrap(<TerminalSettings />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Backend down");
  });
});
