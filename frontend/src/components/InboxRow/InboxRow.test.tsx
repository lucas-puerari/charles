import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";

import type { ItemOut } from "@/lib/api";
import type { InboxTab } from "@/lib/items";

import {
  Approvals,
  Author,
  BranchState,
  InboxHead,
  InboxRow,
  Pipeline,
  Priority,
  TAB_COLUMNS,
  Threads,
  authorOf,
  displayTitle,
  whyLabel,
  type RowProps,
} from "@/components/InboxRow";
import { checksItem } from "@/test-utils/items";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const inTable = (node: ReactNode) => (
  <table>
    <tbody>{node}</tbody>
  </table>
);

const task = (over: Partial<ItemOut> = {}) =>
  checksItem({ source: "notion_tasks", kind: "notion_task", title: "Write the docs", url: "https://notion.so/t1", project: "Ops", ...over });
const comment = (over: Partial<ItemOut> = {}) =>
  checksItem({ source: "notion_docs", kind: "notion_comment", title: "Roadmap: can you check this?", ...over });

function renderRow(props: Partial<RowProps> = {}) {
  const handlers = {
    onOpen: vi.fn(),
    onCheck: vi.fn(),
    onUnsnooze: vi.fn(),
    onStartSession: vi.fn(),
    onSnooze: vi.fn(),
    onDone: vi.fn(),
    onToggleRead: vi.fn(),
  };
  wrap(inTable(<InboxRow item={checksItem()} tab="code" active={false} checked={false} {...handlers} {...props} />));
  return handlers;
}

/** Text of the cells after the title, before the action and the menu. */
const columns = (tab: InboxTab) =>
  screen
    .getAllByRole("cell")
    .slice(3, 3 + TAB_COLUMNS[tab].length)
    .map((c) => c.textContent);

describe("InboxRow helpers", () => {
  it("shows a comment without the page it is on, which has its own column", () => {
    expect(displayTitle(comment({ payload: { page: "Roadmap" } }))).toBe("can you check this?");
    expect(displayTitle(comment())).toBe("Roadmap: can you check this?");
    expect(displayTitle(comment({ payload: { page: "Other" } }))).toBe("Roadmap: can you check this?");
    expect(displayTitle(checksItem({ title: "Roadmap: x", payload: { page: "Roadmap" } }))).toBe("Roadmap: x");
  });

  it("names who an item comes from", () => {
    expect(authorOf(checksItem({ payload: { bot: true } }))).toBe("Dependency bot");
    expect(authorOf(checksItem())).toBe("You");
    expect(authorOf(checksItem({ payload: { author: "Lucas Puerari" } }))).toBe("Lucas Puerari");
    expect(authorOf(checksItem({ kind: "review_requested", payload: { author: "ann" } }))).toBe("ann");
    expect(authorOf(checksItem({ kind: "review_requested" }))).toBeNull();
  });

  it("says why a thread waits for you", () => {
    expect(whyLabel(comment({ payload: { why: "mentioned" } }))).toBe("Mentions you");
    expect(whyLabel(comment({ payload: { why: "your_task" } }))).toBe("On your task");
    expect(whyLabel(comment({ payload: { why: "other" } }))).toBeNull();
    expect(whyLabel(comment())).toBeNull();
  });
});

describe("InboxRow cells", () => {
  const mr = (payload: Record<string, unknown>) => checksItem({ payload: { ref: "o/v2!3", ...payload } });

  it("shows the pipeline state as its mark alone, named on hover, linking the pipeline when known", () => {
    const { rerender } = render(<Pipeline item={mr({ ci: "failed", pipeline_url: "https://gl/p/9" })} />);
    const link = screen.getByRole("link", { name: "CI failed, open the pipeline" });
    expect(link).toHaveAttribute("href", "https://gl/p/9");
    expect(link).toHaveTextContent(/^✗$/);
    expect(link.querySelector("svg")).toBeNull();
    rerender(<Pipeline item={mr({ ci: "running" })} />);
    const running = screen.getByLabelText("CI running");
    expect(running).toHaveTextContent(/^$/);
    expect(running.querySelector('[data-testid="SyncIcon"]')).not.toBeNull();
    expect(screen.queryByRole("link")).toBeNull();
    rerender(<Pipeline item={mr({ ci: "unknown" })} />);
    expect(screen.getByText("-")).toBeInTheDocument();
  });

  it("counts open threads, a dash for none", () => {
    const { rerender } = render(<Threads item={mr({ threads: 3 })} />);
    expect(screen.getByText("3")).toBeInTheDocument();
    rerender(<Threads item={mr({ threads: 0 })} />);
    expect(screen.getByText("-")).toBeInTheDocument();
    rerender(<Threads item={mr({ threads: 0, threads_total: 0 })} />);
    expect(screen.getByText("-")).toBeInTheDocument();
  });

  it("checks a merge request whose threads are all resolved", () => {
    const { rerender } = render(<Threads item={mr({ threads: 0, threads_total: 4 })} />);
    expect(screen.getByRole("img", { name: "All 4 threads resolved" })).toBeInTheDocument();
    rerender(<Threads item={mr({ threads: 0, threads_total: 1 })} />);
    expect(screen.getByRole("img", { name: "The thread is resolved" })).toBeInTheDocument();
    rerender(<Threads item={mr({ threads: 2, threads_total: 4 })} />);
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("shows who opened an MR as their circle, named on hover, a dash when unknown", async () => {
    const { rerender } = render(<Author item={checksItem({ kind: "review_requested", payload: { author: "ann.lee" } })} />);
    const ann = screen.getByRole("img", { name: "ann.lee" });
    expect(ann).toHaveTextContent("AL");
    fireEvent.mouseOver(ann);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("ann.lee");
    rerender(<Author item={checksItem({ source: "notion_tasks", kind: "notion_task", work: "task", payload: { created_by: "Ana Rossi" } })} />);
    expect(screen.getByRole("img", { name: "Ana Rossi" })).toHaveTextContent("AR");
    rerender(<Author item={checksItem({ kind: "review_requested" })} />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("-")).toBeInTheDocument();
  });

  it.each([
    ["an issue", checksItem({ payload: { ref: "o/v2#3", approvals_left: 1 } }), "-"],
    ["a Notion item", checksItem({ source: "notion_tasks", payload: { ref: "o/v2!3", approved: true } }), "-"],
    ["an MR without approval data", mr({}), "-"],
    // GitLab says approved with no rule and nobody approving: that is no approval.
    ["an MR nobody approved", mr({ approved: true, approvals_left: 0 }), "None"],
    ["an MR waiting for approvals", mr({ approvals_left: 1, approved_by: ["ann"] }), "1 left"],
  ])("shows the approvals of %s", (_what, item, label) => {
    render(<Approvals item={item} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it.each([
    ["with every required approval", mr({ approvals_left: 0, approvals_required: 2, approved_by: ["ann", "bob", 7] }), ["ann", "bob"]],
    ["without rules", mr({ approved: true, approvals_left: 0, approved_by: ["ann"] }), ["ann"]],
    ["with no count left", mr({ approved: true, approved_by: ["ann"] }), ["ann"]],
  ])("shows only who approved an MR approved %s", (_what, item, names) => {
    const { container } = render(<Approvals item={item} />);
    expect(screen.getAllByRole("img").map((a) => a.getAttribute("aria-label")).sort()).toEqual(names);
    expect(container).not.toHaveTextContent(/Approved|\d\/\d|left/);
  });

  it("shows who approved as circles with their initials, named on hover, the rest as +N", async () => {
    render(<Approvals item={mr({ approvals_left: 0, approved_by: ["ann.lee", "bob", "cy", "dee"] })} />);
    const ann = screen.getByRole("img", { name: "ann.lee" });
    expect(ann).toHaveTextContent("AL");
    expect(screen.getByRole("img", { name: "bob" })).toHaveTextContent("B");
    expect(screen.queryByRole("img", { name: "cy" })).toBeNull(); // two and a count fit the column
    expect(screen.getByText("+2")).toBeInTheDocument();
    fireEvent.mouseOver(ann);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("ann.lee");
  });

  it("takes the initials from the full name when the host gave it", () => {
    render(<Approvals item={mr({ approvals_left: 0, approved_by: ["puerari"], approver_names: { puerari: "Lucas Puerari" } })} />);
    expect(screen.getByRole("img", { name: "Lucas Puerari" })).toHaveTextContent("LP");
  });

  it("shows no circles when nobody approved yet", () => {
    render(<Approvals item={mr({ approvals_left: 2, approved_by: [] })} />);
    expect(screen.getByText("2 left")).toBeInTheDocument();
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("names the branch with an icon per problem, each explained on hover", async () => {
    const { rerender } = render(<BranchState item={mr({ source_branch: "feat/x", conflicts: true, behind: 4, target_branch: "main" })} />);
    expect(screen.getByText("feat/x")).toHaveAttribute("title", "feat/x");
    expect(screen.getByRole("img", { name: "Conflicts with main" })).toBeInTheDocument();
    const behind = screen.getByRole("img", { name: "4 commits behind main: rebase needed" });
    fireEvent.mouseOver(behind);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("4 commits behind main: rebase needed");
    rerender(<BranchState item={mr({ source_branch: "feat/x", behind: 0 })} />);
    expect(screen.queryByRole("img")).toBeNull();
    rerender(<BranchState item={mr({ merge_status: "need_rebase" })} />);
    expect(screen.getByText("-")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Rebase needed" })).toBeInTheDocument();
    rerender(<BranchState item={mr({})} />);
    expect(screen.getByText("-")).toBeInTheDocument();
  });
});

describe("InboxHead", () => {
  it.each([
    ["tasks", ["Task", "Priority", "Epic", "Estimate", "Depends on", "Author", "Status"]],
    ["code", ["Merge request", "Project", "Worktree", "Branch", "Size", "CI/CD", "Threads", "Author", "Approvals"]],
    ["mentions", ["Comment", "Where", "Thread", "Author", "Why you"]],
  ] as const)("heads the %s tab with its columns", (tab, headers) => {
    render(inTable(<InboxHead tab={tab} />));
    expect(screen.getAllByRole("cell").map((c) => c.textContent).filter(Boolean)).toEqual(headers);
  });
});

describe("InboxRow", () => {
  afterEach(() => vi.restoreAllMocks());

  it("opens on a click, Enter or Space, but not from a control inside it", () => {
    mockFetch();
    const { onOpen, onCheck } = renderRow();
    const row = screen.getByRole("row", { name: "Open Fix login" });
    fireEvent.click(row);
    fireEvent.keyDown(row, { key: "Enter" });
    fireEvent.keyDown(row, { key: " " });
    fireEvent.keyDown(row, { key: "a" });
    expect(onOpen).toHaveBeenCalledTimes(3);
    const box = screen.getByRole("checkbox", { name: "Select Fix login" });
    fireEvent.keyDown(box, { key: "Enter" });
    fireEvent.click(box);
    expect(onCheck).toHaveBeenCalledWith(checksItem());
    expect(onOpen).toHaveBeenCalledTimes(3);
  });

  it("shows a merge request with its reference, state and next step", async () => {
    mockFetch((url) =>
      url === "/api/workspace" ? { folders: ["/w"], repos: [{ path: "/w/v2-login", name: "v2-login", remote: "o/v2", worktree: true, branch: "fix/login" }] } : {},
    );
    const { onStartSession } = renderRow({
      item: checksItem({
        title: "Draft: Fix login",
        unread: true,
        payload: { ref: "o/v2!3", files: 1000, ci: "failed", threads: 2, behind: 1, source_branch: "fix/login", updated_at: "2026-11-17T10:00:00Z" },
      }),
      checked: true,
    });
    const row = screen.getByRole("row", { name: "Open Fix login" });
    expect(within(row).getByLabelText("Unread")).toBeInTheDocument();
    expect(within(row).getByText("!3")).toBeInTheDocument();
    expect(within(row).getByText("Draft")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Select Fix login" })).toBeChecked();
    await waitFor(() => expect(columns("code")).toEqual(["v2", "v2-login", "fix/login", "1000+ files", "✗", "2", "Y", "-"]));
    expect(within(row).getByText("v2-login")).toHaveAttribute("title", "/w/v2-login");
    // Your own MR: "You" in the Author column, not again before the time.
    expect(within(row).getByRole("img", { name: "You" })).toBeInTheDocument();
    expect(within(row).queryByText(/You ·/)).toBeNull();
    fireEvent.click(within(row).getByRole("button", { name: "Fix pipeline" }));
    expect(onStartSession).toHaveBeenCalledTimes(1);
  });

  it("sizes a merge request in files, a dash when unknown", () => {
    mockFetch();
    renderRow({ item: checksItem({ project: null, payload: { ref: "o/v2!3", files: 1 } }) });
    expect(columns("code").slice(0, 4)).toEqual(["-", "-", "-", "1 file"]);
  });

  it("tags a dependency update and names its author", () => {
    mockFetch();
    renderRow({ item: checksItem({ kind: "review_requested", payload: { ref: "o/v2!3", bot: true } }) });
    const row = screen.getByRole("row", { name: "Open Fix login" });
    expect(within(row).getByText("Bot")).toBeInTheDocument();
    expect(within(row).getByRole("img", { name: "Dependency bot" })).toBeInTheDocument();
  });

  it("shows a task with its priority, epic, estimate, status and linked merge requests once each", () => {
    mockFetch();
    const mrItem = checksItem({ id: 20, title: "feat: docs (OPS-1)", url: "https://gl/mr/3" });
    const handlers = renderRow({
      tab: "tasks",
      item: task({
        payload: { task_id: "OPS-1", priority: "High", epic: "Docs", estimate_h: 3, sprint_active: true, status: "In progress", depends_on: [{ task_id: "OPS-0", title: "Design API", url: "https://notion.so/d" }, { task_id: null, title: "A task Charles cannot read", url: null }, "bad", { task_id: 3 }] },
        actions: ["set_status"],
      }),
      // The same MR open twice (failing checks, then threads) links once.
      linked: [mrItem, { ...mrItem, id: 21, kind: "changes_requested" }],
    });
    expect(columns("tasks")).toEqual(["", "Docs", "3 h", "OPS-0A task Charles cannot read", "-", "In progress"]);
    // Each dependency by its ID, its title on hover, linked to its page when it has one.
    expect(screen.getByRole("link", { name: "Design API" })).toHaveAttribute("href", "https://notion.so/d");
    fireEvent.click(screen.getByRole("link", { name: "Design API" }));
    expect(handlers.onOpen).not.toHaveBeenCalled(); // following a dependency does not open the row
    expect(screen.getByRole("img", { name: "Priority: High" }).querySelector('[data-testid="KeyboardDoubleArrowUpIcon"]')).not.toBeNull();
    const row = screen.getByRole("row", { name: "Open Write the docs" });
    expect(within(row).getByText(/Current sprint/)).toBeInTheDocument();
    // Named by the MR title, labelled by its reference.
    const links = within(row).getAllByRole("link", { name: "feat: docs (OPS-1)" });
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveTextContent("!3");
    expect(links[0]).toHaveAttribute("href", "https://gl/mr/3");
  });

  it("links a linked task by its id, and an item with no reference by its title", () => {
    mockFetch();
    renderRow({
      tab: "tasks",
      item: task({ title: "Epic work", payload: { task_id: "OPS-9" } }),
      linked: [
        task({ id: 30, payload: { task_id: "OPS-1" } }),
        checksItem({ id: 31, title: "Loose note", url: null, project: null, payload: {} }),
      ],
    });
    const row = screen.getByRole("row", { name: "Open Epic work" });
    const linkedTask = within(row).getByRole("link", { name: "Write the docs" });
    expect(linkedTask).toHaveTextContent("OPS-1");
    expect(linkedTask).toHaveAttribute("href", "https://notion.so/t1");
    expect(within(row).getByText("Loose note", { selector: "a" })).not.toHaveAttribute("href");
  });

  it("shows each priority as its icon, named on hover, one Charles does not rank as a dash icon", async () => {
    mockFetch();
    const icon = (priority: string) => {
      const { unmount } = render(<Priority item={task({ payload: { priority } })} />);
      const testId = screen.getByRole("img", { name: `Priority: ${priority}` }).querySelector("svg")?.getAttribute("data-testid");
      unmount();
      return testId;
    };
    expect(["Urgent", "High", "Medium", "Low", "Someday"].map(icon)).toEqual([
      "PriorityHighIcon",
      "KeyboardDoubleArrowUpIcon",
      "DragHandleIcon",
      "KeyboardArrowDownIcon",
      "RemoveIcon",
    ]);
    render(<Priority item={task({ payload: { priority: "Low" } })} />);
    fireEvent.mouseOver(screen.getByRole("img", { name: "Priority: Low" }));
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Priority: Low");
  });

  it("names an unknown source by its key on hover", async () => {
    mockFetch();
    renderRow({ item: checksItem({ source: "jira" }) });
    fireEvent.mouseOver(screen.getAllByRole("cell")[1]!.firstElementChild!);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("jira");
  });

  it("shows dashes for a task without details", () => {
    mockFetch();
    renderRow({ tab: "tasks", item: task({ payload: {} }) });
    expect(columns("tasks")).toEqual(["-", "-", "-", "-", "-", ""]);
  });

  it("shows a comment by where it is, how long the thread is, who wrote it and why you", () => {
    mockFetch();
    renderRow({
      tab: "mentions",
      item: comment({ payload: { page: "Roadmap", comments: 1, why: "replied", author: "ann" } }),
    });
    expect(screen.getByRole("row", { name: "Open can you check this?" })).toHaveTextContent("ann ·");
    expect(columns("mentions")).toEqual(["Roadmap", "1", "A", "Answer to you"]);
    expect(screen.getByRole("img", { name: "1 message" })).toBeInTheDocument();
  });

  it("counts the messages of a longer thread and dashes what is unknown", () => {
    mockFetch();
    renderRow({ tab: "mentions", item: comment({ payload: { comments: 4 } }) });
    expect(columns("mentions")).toEqual(["-", "4", "-", "-"]);
    expect(screen.getByRole("img", { name: "4 messages" })).toBeInTheDocument();
  });

  it("offers to unsnooze a snoozed item and says when it comes back", () => {
    mockFetch();
    const item = checksItem({ state: "snoozed", snooze_until: "2026-11-18T08:00:00Z" });
    const { onUnsnooze, onOpen } = renderRow({ item });
    expect(screen.getByText(/^Back /)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Unsnooze" }));
    expect(onUnsnooze).toHaveBeenCalledWith(item);
    expect(onOpen).not.toHaveBeenCalled();
  });

  it("says Back - for a snoozed item without a time", () => {
    mockFetch();
    renderRow({ item: checksItem({ state: "snoozed", snooze_until: null }) });
    expect(screen.getByText("Back -")).toBeInTheDocument();
  });

  it("asks you to decide when an agent left choices, opening the item", () => {
    mockFetch();
    const { onOpen, onStartSession } = renderRow({ decisions: 2 });
    fireEvent.click(screen.getByRole("button", { name: "Decide (2)" }));
    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(onStartSession).not.toHaveBeenCalled();
  });

  it("says an agent is acting on your answer, opening the item", () => {
    mockFetch();
    const { onOpen } = renderRow({ working: 1 });
    fireEvent.click(screen.getByRole("button", { name: "In progress" }));
    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: /Decide/ })).toBeNull();
  });

  it("says a decision waits on someone else, opening the item", () => {
    mockFetch();
    const { onOpen } = renderRow({ waiting: 1 });
    fireEvent.click(screen.getByRole("button", { name: "Waiting" }));
    expect(onOpen).toHaveBeenCalledTimes(1);
  });

  it("says just Decide for one choice", () => {
    mockFetch();
    renderRow({ decisions: 1 });
    expect(screen.getByRole("button", { name: "Decide" })).toBeInTheDocument();
  });

  it("has the row menu with the item's handlers", async () => {
    mockFetch();
    const { onDone, onOpen } = renderRow();
    fireEvent.click(screen.getByRole("button", { name: "More actions" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: /Done/ }));
    expect(onDone).toHaveBeenCalledWith(checksItem());
    expect(onOpen).not.toHaveBeenCalled();
  });
});
