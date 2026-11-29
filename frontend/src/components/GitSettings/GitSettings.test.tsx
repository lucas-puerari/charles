import { fireEvent, screen, waitFor } from "@testing-library/react";

import type { GitStatus } from "@/lib/api";

import { GitSettings } from "@/components/GitSettings";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const READY: GitStatus = {
  installed: true,
  path: "/usr/bin/git",
  version: "git version 2.47.1",
  min_version: "2.5",
  supported: true,
  ready: true,
};

describe("GitSettings", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows git ready, with its install and version", async () => {
    mockFetch(() => READY);
    wrap(<GitSettings />);
    expect(await screen.findByText("Ready")).toBeInTheDocument();
    fireEvent.mouseOver(screen.getByText("git installed"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent("/usr/bin/git");
    expect(screen.getByText("git version 2.47.1 (2.5 or later needed)")).toBeInTheDocument();
    expect(screen.queryByRole("switch")).not.toBeInTheDocument(); // runs need it: nothing to turn off
    expect(screen.getByRole("link", { name: "Setup guide" })).toHaveAttribute("target", "_blank");
  });

  it("says what is missing", async () => {
    mockFetch(() => ({ ...READY, installed: false, path: null, version: null, supported: false, ready: false }));
    wrap(<GitSettings />);
    expect(await screen.findByText("Needs setup")).toBeInTheDocument();
    expect(screen.getByText(/git not installed/)).toHaveTextContent("brew install git");
    expect(screen.queryByText(/or later/)).not.toBeInTheDocument();
  });

  it("names an unreadable version, and a supported git that does not say it as git", async () => {
    mockFetch(() => ({ ...READY, version: null, supported: false, ready: false }));
    const first = wrap(<GitSettings />);
    expect(await screen.findByText("Unknown version: update to 2.5 or later")).toBeInTheDocument();
    first.unmount();
    mockFetch(() => ({ ...READY, version: null }));
    wrap(<GitSettings />);
    expect(await screen.findByText("git (2.5 or later needed)")).toBeInTheDocument();
  });

  it("shows why the status could not be read", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Backend down" }), { status: 500 }));
    wrap(<GitSettings />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Backend down");
  });

  it("asks for a newer git, and checks again on request", async () => {
    const calls = mockFetch(() => ({ ...READY, version: "git version 2.4.0", supported: false, ready: false }));
    wrap(<GitSettings />);
    expect(await screen.findByText("git version 2.4.0: update to 2.5 or later")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() => expect(calls).toHaveLength(2));
  });
});
