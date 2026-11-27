import { fireEvent, screen, waitFor } from "@testing-library/react";

import type { ChangesOut } from "@/lib/api";
import { SessionChanges } from "@/components/SessionChanges";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const SESSION = { id: 7, status: "idle", last_event_at: "2026-11-17T11:30:00Z" };

const changes = (over: Partial<ChangesOut>): ChangesOut => ({ available: true, reason: null, base: "run", files: [], truncated: false, ...over });

describe("SessionChanges", () => {
  it("lists each changed file with its counts, and its diff, a binary or a too large one on request", async () => {
    const calls = mockFetch(() =>
      changes({
        truncated: true,
        files: [
          { path: "a.py", status: "modified", added: 1, removed: 1, binary: false, patch: "@@ -1 +1 @@\n-old\n+new\n" },
          { path: "logo.png", status: "added", added: 0, removed: 0, binary: true, patch: null },
          { path: "big.json", status: "deleted", added: 0, removed: 900, binary: false, patch: null },
        ],
      }),
    );
    wrap(<SessionChanges session={SESSION} />);
    expect(screen.getByRole("status", { name: "Reading the changes" })).toBeInTheDocument();
    expect(await screen.findByText("3 files changed")).toBeInTheDocument();
    expect(screen.getByLabelText("1 added, 901 removed")).toBeInTheDocument();
    expect(screen.getByText("Since the run started, commits included")).toBeInTheDocument();
    expect(screen.getByText(/More files changed than shown here/)).toBeInTheDocument();
    expect(screen.getByText("Modified")).toBeInTheDocument();
    expect(screen.getByText("Added")).toBeInTheDocument();
    expect(screen.getByText("Deleted")).toBeInTheDocument();
    expect(screen.getAllByRole("row").map((r) => r.dataset.kind)).toEqual(["hunk", "del", "add"]);
    expect(screen.getByText("Binary file.")).toBeInTheDocument();
    expect(screen.getByText(/Too large to show here/)).toBeInTheDocument();
    expect(calls.map((c) => c.url)).toEqual([expect.stringMatching(/\/api\/sessions\/7\/changes$/)]);
    fireEvent.click(screen.getByRole("button", { name: "Read the changes again" }));
    await waitFor(() => expect(calls).toHaveLength(2));
  });

  it("counts a single file, and names uncommitted changes as such", async () => {
    mockFetch(() => changes({ base: "head", files: [{ path: "x", status: "added", added: 1, removed: 0, binary: false, patch: "+x" }] }));
    wrap(<SessionChanges session={SESSION} />);
    expect(await screen.findByText("1 file changed")).toBeInTheDocument();
    expect(screen.getByText("Uncommitted changes")).toBeInTheDocument();
  });

  it("says nothing changed", async () => {
    mockFetch(() => changes({ base: null }));
    wrap(<SessionChanges session={SESSION} />);
    expect(await screen.findByText("Nothing changed.")).toBeInTheDocument();
    expect(screen.getByText("0 files changed")).toBeInTheDocument();
    expect(screen.queryByText(/Uncommitted|Since/)).toBeNull();
  });

  it("says why the changes cannot be read, or that reading them failed", async () => {
    mockFetch(() => changes({ available: false, reason: "The session's folder is not in a git repository", base: null }));
    wrap(<SessionChanges session={SESSION} />);
    expect(await screen.findByText(/The changes cannot be read: The session's folder is not in a git repository/)).toBeInTheDocument();
  });

  it("shows a failed read", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Backend down" }), { status: 500 }));
    wrap(<SessionChanges session={SESSION} />);
    expect(await screen.findByText("Backend down")).toBeInTheDocument();
  });
});
