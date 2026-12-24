import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import type { ComponentProps } from "react";

import type { ItemOut } from "@/lib/api";

import { InboxDetail, runOutcome } from "@/components/InboxDetail";
import { mockFetch } from "@/test-utils/fetch";
import { checksItem } from "@/test-utils/items";
import { proposal, run } from "@/test-utils/proposals";
import { wrap } from "@/test-utils/render";

type Props = ComponentProps<typeof InboxDetail>;

function renderDetail(item: ItemOut, props: Partial<Props> = {}) {
  const handlers = {
    onClose: vi.fn(),
    onUnsnooze: vi.fn(),
    onStartSession: vi.fn(),
    onSnooze: vi.fn(),
    onDone: vi.fn(),
    onToggleRead: vi.fn(),
  };
  wrap(<InboxDetail item={item} {...handlers} {...props} />);
  return handlers;
}

const panel = () => within(screen.getByRole("region", { name: "Item details" }));

/** The Details facts as label → text. */
function facts(): Record<string, string> {
  const section = screen.getByRole("region", { name: "Item details" }).querySelector("dl") as HTMLElement;
  const terms = [...section.querySelectorAll("dt")];
  return Object.fromEntries(terms.map((dt) => [dt.textContent, dt.nextElementSibling?.textContent ?? ""]));
}

const MR = checksItem({
  unread: true,
  payload: {
    ref: "o/v2!3",
    ci: "failed",
    threads: 2,
    pipeline_url: "https://gl/p/9",
    approvals_left: 1,
    approved_by: ["ann", 7],
    source_branch: "fix/login",
    target_branch: "main",
    behind: 2,
    files: 4,
    labels: ["bug", 3, "auth"],
    comments: 6,
  },
});

describe("runOutcome", () => {
  it("drops the CLI's leading warnings and keeps the outcome", () => {
    expect(runOutcome("Warning: No project session found with id 75e5\nMerge stopped: conflict")).toBe("Merge stopped: conflict");
    expect(runOutcome("Done.\nWarning: later lines stay")).toBe("Done.\nWarning: later lines stay");
    // Only warnings: better to show them than an empty box.
    expect(runOutcome("Warning: nothing else")).toBe("Warning: nothing else");
  });
});

describe("InboxDetail", () => {
  afterEach(() => vi.restoreAllMocks());

  it("heads the panel with the source, reference, title and state chips", () => {
    mockFetch();
    renderDetail(checksItem({ ...MR, payload: { ...MR.payload, bot: true } }));
    expect(panel().getByText("GitLab · !3")).toBeInTheDocument();
    expect(panel().getByRole("heading", { name: "Fix login" })).toBeInTheDocument();
    const chips = [...screen.getByRole("region", { name: "Item details" }).querySelectorAll(".MuiChip-label")].map((c) => c.textContent);
    expect(chips).toEqual(["Checks failing", "New", "Dependency bot", "CI failed", "2 open threads"]);
    expect(panel().getByRole("link", { name: "Open in GitLab" })).toHaveAttribute("href", MR.url);
    expect(panel().getByRole("button", { name: "Copy link" })).toBeInTheDocument();
  });

  it("lists every known fact of a merge request", () => {
    mockFetch();
    renderDetail(MR);
    expect(facts()).toMatchObject({
      Project: "o/v2",
      Author: "You",
      CI: "✗ Failed",
      "Open threads": "2",
      Messages: "6",
      "Merge state": "Rebase needed: 2 commits behind main",
      Pipeline: "Open pipeline",
      "Approvals needed": "1",
      Branch: "fix/login → main",
      "Changed files": "4",
      Labels: "bug, auth",
    });
    expect(panel().getByRole("link", { name: "Open pipeline" })).toHaveAttribute("href", "https://gl/p/9");
    // Who approved: grouped circles with the initials, named on hover (non-string entries dropped).
    expect(panel().getByRole("img", { name: "ann" })).toHaveTextContent("A");
    expect(Object.keys(facts())).toEqual(expect.arrayContaining(["Changed", "In Charles since"]));
    expect(Object.keys(facts())).not.toContain("Task");
  });

  it("says one open thread, and an unknown target branch", () => {
    mockFetch();
    renderDetail(checksItem({ payload: { ref: "o/v2!3", threads: 1, source_branch: "fix/x" } }));
    expect(panel().getByText("1 open thread")).toBeInTheDocument();
    expect(facts().Branch).toBe("fix/x → ?");
  });

  it("lists the facts of a task, with its merge requests", () => {
    mockFetch();
    const task = checksItem({
      source: "notion_tasks",
      kind: "notion_task",
      title: "Write the docs",
      url: null,
      project: "Ops",
      payload: { task_id: "OPS-1", status: "In progress", estimate_h: 3, depends_on: [{ task_id: "OPS-0", title: "Design API", url: "https://notion.so/d" }], created_by: "Ana Rossi", sprint_active: true, priority: "High", epic: "Docs", due: "2026-12-01" },
    });
    const mr = checksItem({ id: 20, title: "feat: docs (OPS-1)", url: "https://gl/mr/3" });
    renderDetail(task, { linked: [mr] });
    expect(panel().getByText("Notion · OPS-1")).toBeInTheDocument();
    expect(panel().getByText("In progress")).toBeInTheDocument();
    // No link of its own: nothing to copy or open.
    expect(panel().queryByRole("button", { name: "Copy link" })).toBeNull();
    expect(facts()).toMatchObject({
      Estimate: "3 h",
      "Depends on": "OPS-0",
      "Created by": "Ana Rossi",
      Sprint: "Current sprint",
      Priority: "High",
      Epic: "Docs",
      Due: new Date("2026-12-01T00:00:00").toLocaleDateString(),
      "Merge requests": "!3 feat: docs (OPS-1)",
    });
    expect(panel().getByRole("link", { name: "!3 feat: docs (OPS-1)" })).toHaveAttribute("href", "https://gl/mr/3");
    // The overline already names the task.
    expect(Object.keys(facts())).not.toContain("Task");
  });

  it("names the task of a merge request, which its overline does not", () => {
    mockFetch();
    renderDetail(checksItem({ payload: { ref: "o/v2!3", task_id: "OPS-1" } }));
    expect(facts().Task).toBe("OPS-1");
  });

  it("links the task of a merge request", () => {
    mockFetch();
    const task = checksItem({ id: 30, source: "notion_tasks", kind: "notion_task", title: "Write the docs", url: "https://notion.so/t", payload: { task_id: "OPS-1" } });
    renderDetail(MR, { linked: [task] });
    expect(facts().Task).toBe("OPS-1 Write the docs");
  });

  it("names an unknown source as is, and lists a linked item with no reference or link", () => {
    mockFetch();
    const task = checksItem({ source: "jira", kind: "notion_task", title: "Plan", payload: { task_id: "J-1" } });
    const mr = checksItem({ id: 21, title: "Draft", url: null, payload: {} });
    renderDetail(task, { linked: [mr] });
    expect(panel().getByText("jira · J-1")).toBeInTheDocument();
    expect(facts()["Merge requests"]).toBe("Draft");
    expect(panel().getByText(/Draft/, { selector: "a" })).not.toHaveAttribute("href");
  });

  it("shows a comment by its page, who wrote it and why you", () => {
    mockFetch();
    renderDetail(
      checksItem({ source: "notion_docs", kind: "notion_comment", title: "Roadmap: check this", payload: { page: "Roadmap", author: "ann", why: "mentioned" } }),
    );
    expect(panel().getByRole("heading", { name: "check this" })).toBeInTheDocument();
    expect(facts()).toMatchObject({ Page: "Roadmap", From: "ann", "Why you": "Mentions you" });
  });

  it("shows a comment's whole thread, each comment in full", () => {
    mockFetch();
    const long = `Should similar events be stored? ${"x".repeat(300)}`;
    renderDetail(
      checksItem({ source: "notion_docs", kind: "notion_comment", title: "Roadmap: Should", payload: { page: "Roadmap", thread: [{ author: "Ana", at: null, text: long }] } }),
    );
    const thread = within(panel().getByRole("list", { name: "Thread" }));
    expect(thread.getByText(long)).toBeInTheDocument();
    expect(thread.getByText("Ana")).toBeInTheDocument();
  });

  it("acts on the item: its next step, snooze, read state and done", () => {
    mockFetch();
    const item = checksItem({ actions: ["approve"] });
    const h = renderDetail(item);
    // Writes the item offers sit next to its next step (each confirmed first, see FastActions).
    expect(panel().getByRole("button", { name: "Approve" })).toBeInTheDocument();
    fireEvent.click(panel().getByRole("button", { name: "Fix pipeline" }));
    expect(h.onStartSession).toHaveBeenCalledWith(item);
    const snooze = panel().getByRole("button", { name: "Snooze" });
    fireEvent.click(snooze);
    expect(h.onSnooze).toHaveBeenCalledWith(item, snooze);
    fireEvent.click(panel().getByRole("button", { name: "Mark unread" }));
    expect(h.onToggleRead).toHaveBeenCalledWith(item);
    fireEvent.click(panel().getByRole("button", { name: "Done" }));
    expect(h.onDone).toHaveBeenCalledWith(item);
  });

  it("offers Mark read on an unread item", () => {
    mockFetch();
    renderDetail(checksItem({ unread: true }));
    expect(panel().getByRole("button", { name: "Mark read" })).toBeInTheDocument();
  });

  it("brings a snoozed item back instead of acting on it", () => {
    mockFetch();
    const item = checksItem({ state: "snoozed", snooze_until: "2026-11-18T08:00:00Z" });
    const h = renderDetail(item);
    expect(panel().getByText("Snoozed")).toBeInTheDocument();
    expect(panel().queryByRole("button", { name: "Snooze" })).toBeNull();
    expect(panel().queryByRole("button", { name: "Fix pipeline" })).toBeNull();
    expect(facts()["Snoozed until"]).toBe(new Date("2026-11-18T08:00:00Z").toLocaleString());
    fireEvent.click(panel().getByRole("button", { name: "Unsnooze" }));
    expect(h.onUnsnooze).toHaveBeenCalledWith(item);
  });

  it("shows the session Charles started, where to follow it and its outcome", () => {
    mockFetch();
    renderDetail(checksItem({ run: run({ status: "done", finished_at: "2026-11-17T10:00:00Z", result: "Pipeline fixed in abc123" }) }));
    expect(panel().getByText("Finished")).toBeInTheDocument();
    expect(panel().getByText(/^claude · /)).toBeInTheDocument();
    expect(panel().getByRole("link", { name: "Open conversation" })).toHaveAttribute("href", "/sessions?session=4");
    expect(panel().getByText("Pipeline fixed in abc123")).toBeInTheDocument();
  });

  it("points to the sessions list before the session exists", () => {
    mockFetch();
    renderDetail(checksItem({ run: run({ status: "queued", session_id: null, cli: null }) }));
    expect(panel().getByText("Starting")).toBeInTheDocument();
    expect(panel().getByText(/^agent · /)).toBeInTheDocument();
    expect(panel().getByRole("link", { name: "Sessions" })).toHaveAttribute("href", "/sessions");
  });

  it("puts the decisions an agent left on it first", () => {
    mockFetch();
    renderDetail(checksItem(), { proposals: [proposal()] });
    const call = within(panel().getByRole("region", { name: "Proposal: Rollout of the new shape" }));
    expect(call.getByRole("radio", { name: /Hard cutover/ })).toBeInTheDocument();
    expect(panel().getByText("Needs you")).toBeInTheDocument();
  });

  it("lists the decisions already taken on it, with your answer and how each closed", async () => {
    const calls = mockFetch((url) =>
      url.includes("closed=true")
        ? [
            proposal({
              id: 7,
              title: "Keep the demos out of the rollout",
              status: "resolved",
              resolved_at: "2026-11-17T09:00:00Z",
              messages: [
                { role: "user", text: "Option 2:\nPixxel and SSC stay", at: "2026-11-17T08:00:00Z" },
                { role: "agent", text: "Documented it in the thread.", at: "2026-11-17T08:30:00Z" },
                { role: "user", text: "Declined.", at: "2026-11-17T09:00:00Z", closed: true },
              ],
            }),
            proposal({
              id: 6,
              title: "Settled by itself",
              url: null,
              status: "resolved",
              resolved_at: null,
              messages: [{ role: "charles", text: "Closed: the MR left the inbox.", at: "2026-11-17T07:00:00Z", closed: true }],
            }),
          ]
        : [],
    );
    renderDetail(checksItem({ payload: { ...checksItem().payload, ref: "g/app!60" } }));
    const decided = within(await panel().findByRole("listitem", { name: "Decided: Keep the demos out of the rollout" }));
    expect(decided.getByRole("link", { name: /Keep the demos out of the rollout/ })).toHaveAttribute("href", "https://gl/g/app/-/merge_requests/60#note_1");
    expect(decided.getByText("You answered: Option 2: Pixxel and SSC stay")).toBeInTheDocument();
    expect(decided.getByText(/^You closed it .*: Declined\.$/)).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith("/api/proposals?closed=true&ref=g%2Fapp!60"))).toBe(true);
    const settled = within(panel().getByRole("listitem", { name: "Decided: Settled by itself" }));
    expect(settled.queryByRole("link")).toBeNull();
    expect(settled.queryByText(/You answered/)).toBeNull();
    expect(settled.getByText("Charles closed it: Closed: the MR left the inbox.")).toBeInTheDocument();
  });

  it("closes", async () => {
    mockFetch();
    const h = renderDetail(checksItem());
    fireEvent.click(panel().getByRole("button", { name: "Close details" }));
    await waitFor(() => expect(h.onClose).toHaveBeenCalledTimes(1));
  });
});
