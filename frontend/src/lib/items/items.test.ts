import type { ItemOut } from "@/lib/api";
import {
  draftChatOf,
  commentsSinceRun,
  drafting,
  replyDraftOf,
  threadOf,
  branchState,
  sourceLabel,
  buildSections,
  byUrgency,
  draftOf,
  dueOf,
  epicOf,
  filesOf,
  fillPrompt,
  groupByMr,
  guessProject,
  worktreeOf,
  itemTime,
  kindLabel,
  labelsOf,
  approversOf,
  linkedItems,
  pipelineUrl,
  primaryAction,
  providerTitle,
  rebaseNeeded,
  refOf,
  runFromItem,
  secondaryActions,
  sectionOf,
  sessionLabel,
  shortRef,
  tabOf,
  taskIdsIn,
  workGroup,
} from "@/lib/items";
import { PROMPTS, checksItem, presented } from "@/test-utils/items";

const item = (over: Partial<ItemOut> = {}): ItemOut => presented({
  id: 1,
  source: "gitlab",
  kind: "review_requested",
  title: "feat: add things",
  url: "https://gl/x/-/merge_requests/42",
  project: "acme/webshop/api",
  state: "open",
  snooze_until: null,
  payload: {
    ref: "acme/webshop/api!42",
    author: "ana",
    updated_at: "2026-11-17T10:00:00Z",
  },
  first_seen_at: "2026-11-17T11:59:00Z",
  updated_at: "2026-11-17T11:59:00Z",
  run: null,
  actions: [],
  unread: false,
  ...over,
});

describe("MR merge and rebase state", () => {
  it("keeps conflicts separate from rebase need and leaves action selection unchanged", () => {
    const both = item({ kind: "merge_conflict", actions: ["rebase"], payload: { conflicts: true, merge_status: "need_rebase", behind: 4 } });
    expect(rebaseNeeded(both)).toEqual({ needed: true, behind: 4 });
    expect(primaryAction(both)).toBe("rebase");
    expect(rebaseNeeded(item({ payload: {} }))).toBeNull();
    expect(rebaseNeeded(item({ payload: { behind: 0 } }))).toEqual({ needed: false, behind: 0 });
    expect(rebaseNeeded(item({ payload: { behind: 5, merge_status: "mergeable" } }))).toEqual({ needed: true, behind: 5 });
    expect(rebaseNeeded(item({ payload: { merge_status: "need_rebase", behind: null } }))).toEqual({ needed: true, behind: null });
    expect(rebaseNeeded(item({ payload: { behind: "5", merge_status: "mergeable" } }))).toEqual({ needed: false, behind: null });
    expect(rebaseNeeded(item({ payload: { behind: 1.5 } }))).toEqual({ needed: false, behind: null });
  });

  it("sums the branch up in one state: conflicts first, then how far behind, the detail for the tooltip", () => {
    const target = { target_branch: "main" };
    expect(branchState(item({ payload: { ...target, conflicts: true, behind: 4 } }))).toEqual({
      label: "Conflicts",
      detail: "Conflicts with main; 4 commits behind main",
      warn: true,
    });
    expect(branchState(item({ payload: { conflicts: true } }))?.detail).toBe("Conflicts with the target");
    expect(branchState(item({ payload: { ...target, behind: 1 } }))).toEqual({ label: "1 behind", detail: "Rebase needed: 1 commit behind main", warn: true });
    expect(branchState(item({ payload: { merge_status: "need_rebase" } }))).toEqual({ label: "Rebase", detail: "Rebase needed", warn: true });
    expect(branchState(item({ payload: { ...target, behind: 0 } }))).toEqual({ label: "Up to date", detail: "Up to date with main", warn: false });
    expect(branchState(item({ payload: {} }))).toBeNull();
  });

  it("reads Draft from the flag or the title prefix", () => {
    expect(draftOf(item({ title: "Draft: feat: x" }))).toEqual({ draft: true, title: "feat: x" });
    expect(draftOf(item({ title: "[Draft] feat: x" }))).toEqual({ draft: true, title: "feat: x" });
    expect(draftOf(item({ title: "feat: x", payload: { draft: true } }))).toEqual({ draft: true, title: "feat: x" });
    expect(draftOf(item({ title: "feat: draft x" }))).toEqual({ draft: false, title: "feat: draft x" });
  });
});

describe("provider-neutral reading", () => {
  it("groups a GitHub pull request like a GitLab merge request, and names the source", () => {
    const pr = (id: number, kind: string) => item({ id, kind, source: "github", payload: { ref: "o/r#5" } });
    const { leads, members } = groupByMr([pr(1, "changes_requested"), pr(2, "checks_failed"), item({ id: 3, source: "github", kind: "issue_assigned", payload: { ref: "o/r#5" } })]);
    expect(leads.map((i) => i.id)).toEqual([2, 3]);
    expect(members.get(2)?.map((i) => i.id)).toEqual([2, 1]);
    expect(shortRef(leads[0]!)).toBe("#5");
    expect(sourceLabel(leads[0]!)).toBe("GitHub");
    expect(sourceLabel({ ...leads[0]!, source_name: "" })).toBe("github");
    expect(sessionLabel({ ...leads[0]!, session_label: "" })).toBe("Start session");
  });
});

describe("groupByMr", () => {
  const mr = (id: number, kind: string, over: Partial<ItemOut> = {}) =>
    item({ id, kind, source: "gitlab", payload: { ref: "g/app!7" }, ...over });

  it("makes one row per merge request, led by the most urgent item, unread when any item is", () => {
    const threads = mr(1, "changes_requested", { unread: true });
    const ci = mr(2, "checks_failed");
    const other = item({ id: 3, kind: "checks_failed", source: "gitlab", payload: { ref: "g/app!8" } });
    const task = item({ id: 4, kind: "notion_task", source: "notion_tasks", payload: { ref: "x" } });
    const { leads, members } = groupByMr([threads, ci, other, task]);
    expect(leads.map((l) => l.id)).toEqual([2, 3, 4]);
    expect(leads[0]!.unread).toBe(true);
    expect(members.get(2)?.map((m) => m.id)).toEqual([2, 1]);
    expect(members.get(3)?.map((m) => m.id)).toEqual([3]);
  });

  it("is led by the item a session works on, so the whole row moves to With sessions", () => {
    const running = mr(1, "merge_conflict", { run: { id: 9, cli: "claude", status: "running", session_id: 1, agent_id: null, prompt_id: null, prompt_version: null, created_at: "", finished_at: null, result: null } });
    const { leads } = groupByMr([mr(2, "checks_failed"), running]);
    expect(leads.map((l) => l.id)).toEqual([1]);
    expect(sectionOf(leads[0]!)).toBe("sessions");
  });
});

describe("inbox items", () => {
  it("groups by the work you do", () => {
    const task = (id: number, status: string) =>
      item({ id, source: "notion_tasks", kind: "notion_task", payload: { status, updated_at: `2026-11-1${id % 10}T10:00:00Z` } });
    const items = [
      item({ id: 1, kind: "changes_requested" }),
      item({ id: 2, kind: "review_requested" }),
      item({ id: 3, kind: "review_requested", payload: { bot: true } }),
      item({ id: 4, kind: "ready_to_merge" }),
      item({ id: 5, source: "notion_docs", kind: "notion_comment" }),
      task(6, "In progress"),
      task(7, "BLOCKED"),
      task(8, "Review"),
      task(9, "Not started"),
      item({ id: 10, kind: "issue_assigned" }),
      item({ id: 11, source: "jira", kind: "other" }),
      task(12, "Doing"),
    ];
    expect(items.map((i) => [i.id, workGroup(i)])).toEqual([
      [1, "author"],
      [2, "reviewer"],
      [3, "bots"],
      [4, "author"],
      [5, "reply"],
      [6, "doing"],
      [7, "doing"],
      [8, "in_review"],
      [9, "up_next"],
      [10, "up_next"],
      [11, "up_next"],
      [12, "doing"],
    ]);
    expect(workGroup(item({ kind: "gitlab_mention" }))).toBe("reply");
    expect(tabOf(item({ kind: "gitlab_mention" }))).toBe("mentions");
    expect(tabOf(item({ source: "notion_tasks", kind: "notion_comment" }))).toBe("mentions"); // a comment on a task
    expect(tabOf(item({ source: "notion_tasks", kind: "notion_task" }))).toBe("tasks");
    const run = { id: 1, cli: "pi", session_id: null, agent_id: null, prompt_id: null, prompt_version: null, created_at: "", finished_at: null, result: null };
    const delegated = item({ id: 13, kind: "checks_failed", run: { ...run, status: "running" } });
    const finished = item({ id: 14, kind: "checks_failed", run: { ...run, status: "done" } });
    expect(sectionOf(delegated)).toBe("sessions");
    // A comment whose reply an agent drafts stays where you answer it: the reply is still yours to send.
    expect(sectionOf(item({ id: 15, kind: "notion_comment", work: "reply", run: { ...run, status: "running" } }))).toBe("reply");
    expect(sectionOf(finished)).toBe("author"); // back to you once the session ends
    const snoozed = [item({ id: 20, state: "snoozed" })];
    const sections = buildSections([...items, delegated, finished], snoozed);
    // tasks: one section per status, in progress first, then in review, then up next; alphabetical inside a group
    expect(sections.map((s) => s.key)).toEqual([
      "sessions", // first: what a session is on now
      "author",
      "reviewer",
      "bots",
      "reply",
      "task:BLOCKED",
      "task:Doing",
      "task:In progress",
      "task:Review",
      "task:Issue assigned",
      "task:Not started",
      "task:other",
      "snoozed",
    ]);
    expect(sections.find((s) => s.key === "task:In progress")?.hint).toBe("Tasks you are working on");
    const twice = buildSections([task(6, "In progress"), task(2, "In progress"), task(3, "")], []);
    expect(twice.map((s) => [s.label, s.items.map((i) => i.id)])).toEqual([
      ["In progress", [6, 2]], // newest edit first
      ["No status", [3]],
    ]);
    const ranked = (id: number, priority?: string) => ({ ...task(id, "Doing"), payload: { ...task(id, "Doing").payload, priority } });
    const byPriority = buildSections([ranked(6), ranked(2, "Low"), ranked(3, "High"), ranked(4, "Medium"), ranked(5, "High")], []);
    expect(byPriority[0]!.items.map((i) => i.id)).toEqual([5, 3, 4, 2, 6]); // highest first, newest edit first within, none last
    expect(buildSections([], [])).toEqual([]);
    expect(kindLabel(task(6, "In progress"))).toBe("In progress");
    expect(kindLabel(item({ kind: "notion_task", payload: {} }))).toBe("Assigned to you");
    expect(kindLabel(item({ kind: "weird" }))).toBe("weird");
  });

  it("picks one primary action", () => {
    expect(primaryAction(item({ actions: ["merge"] }))).toBe("merge");
    // someone else's MR: review it first; Approve goes to the menu
    expect(primaryAction(item({ actions: ["approve"] }))).toBe("start_session");
    expect(secondaryActions(item({ actions: ["approve"] }))).toEqual(["approve"]);
    // its review found nothing on the current head: approve it; once approved, review again
    expect(primaryAction(item({ actions: ["approve"], review_clean: true }))).toBe("approve");
    expect(secondaryActions(item({ actions: ["approve"], review_clean: true }))).toEqual([]);
    expect(primaryAction(item({ actions: [], review_clean: true }))).toBe("start_session");
    // a dependency update: merge when green, else rebase, else retry the pipeline, else wait for CI
    const bot = (actions: ItemOut["actions"]) => item({ actions, payload: { bot: true } });
    expect(primaryAction(bot(["approve", "merge"]))).toBe("merge");
    expect(secondaryActions(bot(["approve", "merge"]))).toEqual(["approve"]);
    expect(primaryAction(bot(["approve", "rebase", "retry_pipeline"]))).toBe("rebase");
    expect(primaryAction(bot(["approve", "retry_pipeline"]))).toBe("retry_pipeline");
    expect(primaryAction(bot(["approve"]))).toBe("none");
    expect(primaryAction(item({ kind: "merge_conflict", actions: ["rebase"] }))).toBe("rebase");
    expect(primaryAction(item({ kind: "checks_failed", actions: ["retry_pipeline"] }))).toBe("start_session");
    expect(secondaryActions(item({ kind: "checks_failed", actions: ["retry_pipeline"] }))).toEqual(["retry_pipeline"]);
    expect(sessionLabel(item({ kind: "checks_failed" }))).toBe("Fix pipeline");
    expect(sessionLabel(item({ kind: "weird" }))).toBe("Start session");
    expect(sessionLabel(item({ payload: { bot: true } }))).toBe("Start session");
    expect(primaryAction(item({ kind: "notion_comment", actions: ["reply"] }))).toBe("reply");
    // a task: its status has its own column, the next step is working on it
    expect(primaryAction(item({ kind: "notion_task", actions: ["set_status"] }))).toBe("start_session");
    expect(secondaryActions(item({ kind: "notion_task", actions: ["set_status"] }))).toEqual([]);
    expect(primaryAction(item({ actions: [] }))).toBe("start_session");
  });

  it("links tasks and merge requests through the task ID in the title", () => {
    const task = item({ id: 1, source: "notion_tasks", kind: "notion_task", payload: { task_id: "MRCV2-7" } });
    const mr = item({ id: 2, title: "feat: x (MRCV2-7)" });
    const other = item({ id: 3, title: "feat: y (MRCV2-70)" });
    expect(taskIdsIn("a MRCV2-7 b MRCV2-7 c AB-1")).toEqual(["MRCV2-7", "AB-1"]);
    expect(linkedItems(task, [task, mr, other]).map((i) => i.id)).toEqual([2]);
    expect(linkedItems(mr, [task, mr, other]).map((i) => i.id)).toEqual([1]);
    expect(linkedItems(item({ title: "no id" }), [task])).toEqual([]);
    expect(linkedItems(item({ source: "notion_tasks", kind: "notion_task", payload: {} }), [mr])).toEqual([]);
  });

  it("orders by urgency then age, and formats refs and times", () => {
    const older = item({
      id: 1,
      payload: { updated_at: "2026-11-01T00:00:00Z" },
    });
    const newer = item({
      id: 2,
      payload: { updated_at: "2026-11-10T00:00:00Z" },
    });
    expect([newer, older].sort(byUrgency).map((i) => i.id)).toEqual([1, 2]);
    expect(byUrgency(item({ kind: "x" }), item({ kind: "y" }))).toBe(0);
    expect(itemTime(item({ payload: {} }))).toBe("2026-11-17T11:59:00Z");
    expect(shortRef(item())).toBe("!42");
    expect(
      shortRef(item({ payload: { ref: "g/p#12" }, source: "gitlab" })),
    ).toBe("#12");
    expect(shortRef(item({ payload: { ref: "weird" } }))).toBeNull();
    expect(shortRef(item({ source: "notion_tasks" }))).toBeNull();
    expect(shortRef(item({ source: "notion_tasks", kind: "notion_task", payload: { task_id: "MRCV2-7" } }))).toBe("MRCV2-7");
    expect(shortRef(item({ payload: {} }))).toBeNull();
  });
});

describe("worktreeOf", () => {
  it("finds the checkout of the MR branch in the same project, worktrees first", () => {
    const repo = (path: string, remote: string | null, branch: string | null, worktree = false) => ({
      path,
      name: path.split("/").pop() ?? "",
      remote,
      worktree,
      branch,
    });
    const mr = (over: Partial<ItemOut> = {}) => checksItem({ payload: { ref: "o/v2!3", source_branch: "feat/x" }, ...over });
    const main = repo("/w/v2", "O/V2", "feat/x");
    const wt = repo("/w/v2-x", "o/v2", "feat/x", true);
    expect(worktreeOf(mr(), [main, wt])).toBe(wt);
    expect(worktreeOf(mr(), [main])).toBe(main); // the main clone when no worktree has it
    expect(worktreeOf(mr(), [repo("/w/v2", "o/v2", "main"), repo("/w/other", "o/other", "feat/x")])).toBeNull();
    expect(worktreeOf(mr({ project: null }), [main])).toBeNull();
    expect(worktreeOf(mr({ payload: { ref: "o/v2!3" } }), [main])).toBeNull();
  });
});

describe("runFromItem", () => {
  it("prefills title, instructions, project and agent", () => {
    const repo = (path: string, remote: string | null, worktree = false) => ({
      path,
      name: path.split("/").pop() ?? "",
      remote,
      worktree,
      branch: null,
    });
    const repos = [repo("/w/v2-review", "o/v2", true), repo("/w/v2", "o/v2"), repo("/w/other", null)];
    expect(guessProject(checksItem(), repos)).toBe("/w/v2-review"); // same remote wins (list order: main clones first from the API)
    expect(guessProject(checksItem({ project: "x/other" }), repos)).toBe("/w/other"); // fallback: folder name
    expect(guessProject(checksItem({ project: "x/none" }), repos)).toBe("");
    expect(guessProject(checksItem({ project: null }), repos)).toBe("");
    const run = runFromItem(checksItem(), [], PROMPTS);
    expect(run).toMatchObject({ title: "Checks failing: o/v2!3 Fix login", cli: "claude", source_item_id: 7 });
    expect(run.prompt).toBe("Fix the checks of https://gl/o/v2/-/merge_requests/3 (Fix login, o/v2!3) in o/v2.");
    expect(runFromItem(checksItem({ source: "notion_tasks", kind: "notion_task", project: null }), []).title).toBe("Assigned to you: Fix login");
    const comment = checksItem({ source: "notion_tasks", kind: "notion_comment", payload: { page: "Spec" } });
    expect(runFromItem(comment, [], PROMPTS).prompt).toBe('Answer on "Spec" {{unknown}}'); // unknown placeholders stay
    const task = checksItem({ source: "notion_tasks", kind: "notion_task", title: "Rename (x)", payload: { ref: "p1", task_id: "MRCV2-9" } });
    expect(fillPrompt("{{task_id}} {{ref}}", task)).toBe("MRCV2-9 p1");
    expect(fillPrompt("{{task_id}}", checksItem({ title: "feat: y (MRCV2-12)" }))).toBe("MRCV2-12"); // from an MR title
    // no prompt for the kind: title and link
    expect(runFromItem(checksItem({ kind: "review_requested" }), [], PROMPTS).prompt).toBe("Fix login\n\nhttps://gl/o/v2/-/merge_requests/3");
    expect(runFromItem(checksItem({ kind: "other", url: null }), []).prompt).toBe("Fix login");
  });
});

describe("providerTitle", () => {
  it("names function and provider", () => {
    expect(providerTitle({ name: "GitLab", category: "code_host" })).toBe("Code · GitLab");
    expect(providerTitle({ name: "Notion", category: "tasks" })).toBe("Tasks · Notion");
    expect(providerTitle({ name: "Notion", category: "docs" })).toBe("Documentation · Notion");
    expect(providerTitle({ name: "Jira", category: "other" })).toBe("Jira");
  });
});

describe("payload readers", () => {
  it("read the typed fields an item may carry, null or empty otherwise", () => {
    const full = item({
      payload: {
        ref: "g/p!3",
        epic: "Billing",
        due: "2026-12-01",
        pipeline_url: "https://gl/p/-/pipelines/9",
        files: 12,
        labels: ["bug", 3, "ui"],
      },
    });
    expect(refOf(full)).toBe("g/p!3");
    expect(epicOf(full)).toBe("Billing");
    expect(dueOf(full)).toBe("2026-12-01");
    expect(pipelineUrl(full)).toBe("https://gl/p/-/pipelines/9");
    expect(filesOf(full)).toBe(12);
    expect(labelsOf(full)).toEqual(["bug", "ui"]); // non-string labels are dropped
    expect(approversOf(item({ payload: { approved_by: ["ann", 7, "bob"] } }))).toEqual(["ann", "bob"]);
    expect(approversOf(item({ payload: { approved_by: "ann" } }))).toEqual([]);
    // Full names when the host gave them, else the username.
    const named = { approved_by: ["mrossi", "ann"], approver_names: { mrossi: "Mario Rossi", ann: 7 } };
    expect(approversOf(item({ payload: named }))).toEqual(["Mario Rossi", "ann"]);
    expect(approversOf(item({ payload: { approved_by: ["ann"], approver_names: null } }))).toEqual(["ann"]);
    const empty = item({ payload: { ref: 7, epic: "", due: "", pipeline_url: null, files: "12", labels: "bug" } });
    expect(refOf(empty)).toBeNull();
    expect(epicOf(empty)).toBeNull();
    expect(dueOf(empty)).toBeNull();
    expect(pipelineUrl(empty)).toBeNull();
    expect(filesOf(empty)).toBeNull();
    expect(labelsOf(empty)).toEqual([]);
    expect(epicOf(item({ payload: {} }))).toBeNull();
    expect(dueOf(item({ payload: { due: 20261201 } }))).toBeNull();
  });

  it("handles items with missing or odd fields", () => {
    // GitLab work that is not a mention goes under Code.
    expect(tabOf(item({ kind: "checks_failed" }))).toBe("code");
    // A Notion task without a task ID has no short ref.
    expect(shortRef(item({ source: "notion_tasks", kind: "notion_task", payload: { task_id: 7 } }))).toBeNull();
    // A Notion task without a status is still to start.
    expect(workGroup(item({ source: "notion_tasks", kind: "notion_task", payload: {} }))).toBe("up_next");
    // GitLab items without a ref are never merged into one row.
    const noRef = groupByMr([item({ id: 1, payload: {} }), item({ id: 2, payload: {} })]);
    expect(noRef.leads.map((i) => i.id)).toEqual([1, 2]);
    // Your own MR that can be approved but not merged: approve it.
    expect(primaryAction(item({ kind: "changes_requested", actions: ["approve"] }))).toBe("approve");
  });
});

describe("comment threads and drafted replies", () => {
  it("reads the thread, skipping what is not a comment", () => {
    expect(threadOf(item({ payload: { thread: [null, { author: 1, at: 2, text: 3 }, { author: "Ana", at: "t", text: "hi" }] } }))).toEqual([
      { author: null, at: null, text: "" },
      { author: "Ana", at: "t", text: "hi" },
    ]);
    expect(threadOf(item({ payload: {} }))).toEqual([]);
  });

  it("reads a drafted reply and whether one is being drafted", () => {
    expect(replyDraftOf(item({ payload: { draft: { text: "Stored." } } }))).toBe("Stored.");
    expect(replyDraftOf(item({ payload: { draft: { text: 4 } } }))).toBeNull();
    expect(replyDraftOf(item({ payload: { draft: true } }))).toBeNull(); // a merge request's draft flag
    expect(replyDraftOf(item({ payload: { draft: null } }))).toBeNull();
    expect(drafting(item({ run: null }))).toBe(false);
  });

  it("counts the comments added after the item's latest run started", () => {
    const thread = [
      { author: "Ana", at: "2026-11-17T09:00:00Z", text: "asked" },
      { author: "Ana", at: null, text: "no time" },
      { author: "Bob", at: "2026-11-18T09:00:00Z", text: "answered" },
    ];
    const run = { id: 1, cli: null, status: "done" as const, session_id: null, agent_id: null, prompt_id: null, prompt_version: null, created_at: "2026-11-17T10:00:00Z", finished_at: "2026-11-17T10:05:00Z", result: null };
    expect(commentsSinceRun(item({ payload: { thread }, run }))).toBe(1);
    expect(commentsSinceRun(item({ payload: { thread }, run: null }))).toBe(0);
    expect(commentsSinceRun(item({ payload: { thread }, run: { ...run, created_at: "not a time" } }))).toBe(0);
  });

  it("reads the chat about a draft, skipping what is not a message", () => {
    const messages = [null, { role: "charles", text: "x" }, { role: "user", text: 4 }, { role: "user", text: "Shorter." }, { role: "agent", text: "Ok.", at: "t" }];
    expect(draftChatOf(item({ payload: { draft: { messages } } }))).toEqual([
      { role: "user", text: "Shorter.", at: null },
      { role: "agent", text: "Ok.", at: "t" },
    ]);
    expect(draftChatOf(item({ payload: { draft: { messages: "?" } } }))).toEqual([]);
    expect(draftChatOf(item({ payload: { draft: true } }))).toEqual([]);
    expect(draftChatOf(item({ payload: {} }))).toEqual([]);
  });
});
