// How attention items are labeled, ordered and grouped, and the session each one can start.

import type { ItemAction, ItemOut, PromptOut, Repo, RunIn } from "@/lib/api";

/** The provider an item comes from, as named in Integrations ("GitLab", "Notion"). */
export function sourceLabel(item: ItemOut): string {
  return item.source_name || item.source;
}

/** Home tabs, one per kind of work; each shows its items in the usual sections. */
export const INBOX_TABS = [
  { key: "tasks", label: "Tasks" },
  { key: "code", label: "Code" },
  { key: "mentions", label: "Mentions" },
] as const;

export type InboxTab = (typeof INBOX_TABS)[number]["key"];

/** The tab an item belongs to: comments for you, tasks, and everything else (code) under Code. */
export function tabOf(item: ItemOut): InboxTab {
  return item.tab;
}

/** Assigned issues do not belong in the inbox's Code tab; mentions on issues still do. */
export function isInboxItem(item: ItemOut): boolean {
  return item.kind !== "issue_assigned";
}

export function isBot(item: ItemOut): boolean {
  return item.payload.bot === true;
}

/** When the source last changed the item (falls back to when Charles first saw it). */
export function itemTime(item: ItemOut): string {
  return typeof item.payload.updated_at === "string" ? item.payload.updated_at : item.first_seen_at;
}

/** Short reference shown in lists: "!42" for a GitLab MR, "#12" for a pull request or issue, a task's ID. */
export function shortRef(item: ItemOut): string | null {
  return item.short_ref;
}

export function byUrgency(a: ItemOut, b: ItemOut): number {
  const u = a.urgency - b.urgency;
  return u !== 0 ? u : itemTime(a).localeCompare(itemTime(b)); // oldest first within the same urgency
}

function hasActiveRun(item: ItemOut): boolean {
  return item.run?.status === "queued" || item.run?.status === "running";
}

/** Rows of a list: one per merge or pull request, and the open items each row stands for (``members``, lead first). */
export interface Grouped {
  leads: ItemOut[];
  members: Map<number, ItemOut[]>;
}

/**
 * One row per merge or pull request. A code host gives one item per problem (failing CI, threads, conflicts), so
 * the same request would show up several times: its items share a ``group_key``. The row is led by the item a session is working on, else the most
 * urgent one; it is unread when any of its items is. Everything else stays one row per item.
 */
export function groupByMr(items: ItemOut[]): Grouped {
  const groups = new Map<string, [ItemOut, ...ItemOut[]]>();
  for (const i of items) {
    const key = i.group_key ? `group:${i.group_key}` : `id:${i.id}`;
    const group = groups.get(key);
    if (group) group.push(i);
    else groups.set(key, [i]);
  }
  const leads: ItemOut[] = [];
  const members = new Map<number, ItemOut[]>();
  for (const group of groups.values()) {
    const unread = group.some((i) => i.unread);
    const [top, ...rest] = group.sort((a, b) => Number(hasActiveRun(b)) - Number(hasActiveRun(a)) || byUrgency(a, b));
    const lead = { ...top, unread };
    leads.push(lead);
    members.set(lead.id, [lead, ...rest]);
  }
  return { leads, members };
}

/** What kind of work an item asks of you; tasks by their status. */
export type WorkKey = "author" | "reviewer" | "bots" | "reply" | "doing" | "in_review" | "up_next";

function taskStatus(item: ItemOut): string {
  return typeof item.payload.status === "string" ? item.payload.status.toLowerCase() : "";
}

export function workGroup(item: ItemOut): WorkKey {
  if (isBot(item)) return "bots";
  if (item.work === "author" || item.work === "reviewer" || item.work === "reply") return item.work;
  if (item.work === "task") {
    const status = taskStatus(item);
    if (status.includes("progress") || status.includes("blocked") || status === "doing") return "doing";
    if (status.includes("review")) return "in_review";
  }
  return "up_next";
}

/** Inbox sections: what sessions work on first, then triage in the order you work through it, tasks and snoozed. */
export const SECTIONS = [
  // First in every tab: what a session is working on now.
  { key: "sessions", label: "With sessions", hint: "A session is on it; it comes back here when it ends", collapsed: false },
  { key: "author", label: "As author", hint: "Your merge and pull requests: fix CI, threads or conflicts, or merge", collapsed: false },
  { key: "reviewer", label: "As reviewer", hint: "Merge and pull requests by others waiting for your review", collapsed: false },
  { key: "bots", label: "Opened by bots", hint: "Dependency updates: merge when green, rebase or retry otherwise", collapsed: false },
  { key: "reply", label: "Waiting for your answer", hint: "Comments that mention you or answer you", collapsed: false },
  { key: "tasks", label: "Tasks", hint: "Your tasks: in progress, in review, up next", collapsed: false },
  { key: "snoozed", label: "Snoozed", hint: "Back at the time you chose", collapsed: true },
] as const;

/** A fixed section, or one per task status in place of "tasks" ("task:In progress"). */
export type SectionKey = (typeof SECTIONS)[number]["key"] | `task:${string}`;

export interface Section {
  key: SectionKey;
  label: string;
  hint: string;
  items: ItemOut[];
}

type TaskWork = Extract<WorkKey, "doing" | "in_review" | "up_next">;

const TASK_ORDER: Record<TaskWork, number> = { doing: 0, in_review: 1, up_next: 2 };

function isTaskWork(work: WorkKey): work is TaskWork {
  return work in TASK_ORDER;
}

/** What proposals point to: "group/project!7" of a merge request, a task's ref; else null. */
export function refOf(item: ItemOut): string | null {
  return typeof item.payload.ref === "string" ? item.payload.ref : null;
}

/**
 * Where an open item goes: a running session takes it out of the triage sections. Not a comment: its run only
 * drafts the reply, which you still send (and moving the row would close the reply box open on it).
 */
export function sectionOf(item: ItemOut): SectionKey {
  if (item.work !== "reply" && item.run && (item.run.status === "queued" || item.run.status === "running")) return "sessions";
  const work = workGroup(item);
  return isTaskWork(work) ? "tasks" : work;
}

const TASK_HINT: Record<TaskWork, string> = {
  doing: "Tasks you are working on",
  in_review: "Tasks waiting for a review",
  up_next: "Tasks still to start",
};

/** The status of a task as written at its source ("No status" when empty); other assigned work by its kind. */
export function taskStatusLabel(item: ItemOut): string {
  if (item.work !== "task") return item.kind_label;
  return typeof item.payload.status === "string" && item.payload.status.trim() ? item.payload.status.trim() : "No status";
}

const PRIORITY_RANK: Record<string, number> = { urgent: 0, critical: 0, high: 1, medium: 2, low: 3 };

/** Notion priority of a task as written there, or null. */
export function priorityOf(item: ItemOut): string | null {
  return typeof item.payload.priority === "string" && item.payload.priority.trim() ? item.payload.priority.trim() : null;
}

/** Highest first; an unknown or missing priority goes last. */
export function priorityRank(item: ItemOut): number {
  return PRIORITY_RANK[priorityOf(item)?.toLowerCase() ?? ""] ?? 9;
}

/** Notion epic of a task, or null. */
export function epicOf(item: ItemOut): string | null {
  return typeof item.payload.epic === "string" && item.payload.epic ? item.payload.epic : null;
}

/** A task another one waits for. */
export interface Dependency {
  task_id: string | null;
  title: string;
  url: string | null;
}

/** The open tasks a task depends on, as its provider reports them; malformed entries are skipped. */
export function dependsOnOf(item: ItemOut): Dependency[] {
  const raw = item.payload.depends_on;
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((d: unknown): Dependency[] => {
    if (typeof d !== "object" || d === null) return [];
    const { task_id, title, url } = d as Record<string, unknown>;
    if (typeof title !== "string") return [];
    return [{ task_id: typeof task_id === "string" ? task_id : null, title, url: typeof url === "string" ? url : null }];
  });
}

/** Due date of a task (YYYY-MM-DD or an ISO time), or null. */
export function dueOf(item: ItemOut): string | null {
  return typeof item.payload.due === "string" && item.payload.due ? item.payload.due : null;
}

/** One section per task status: in progress first, then in review, then the rest; inside, highest priority first, then newest edit. */
function taskSections(tasks: ItemOut[]): Section[] {
  const byStatus = new Map<string, [ItemOut, ...ItemOut[]]>();
  for (const t of tasks) {
    const label = taskStatusLabel(t);
    const list = byStatus.get(label);
    if (list) list.push(t);
    else byStatus.set(label, [t]);
  }
  return [...byStatus.entries()]
    .map(([label, list]) => {
      // Only items that sectionOf puts under "tasks" get here, so their work is a task status.
      const group = workGroup(list[0]) as TaskWork;
      list.sort((a, b) => priorityRank(a) - priorityRank(b) || itemTime(b).localeCompare(itemTime(a)));
      return { key: `task:${label}` as const, label, hint: TASK_HINT[group], items: list, order: TASK_ORDER[group] };
    })
    .sort((a, b) => a.order - b.order || a.label.localeCompare(b.label))
    .map(({ order: _order, ...section }) => section);
}

/** Non-empty sections in order. Triage: most urgent, then longest waiting. Tasks: one section per status. */
export function buildSections(items: ItemOut[], snoozed: ItemOut[]): Section[] {
  return SECTIONS.flatMap((s): Section[] => {
    if (s.key === "tasks") return taskSections(items.filter((i) => sectionOf(i) === "tasks"));
    const mine = s.key === "snoozed" ? [...snoozed] : items.filter((i) => sectionOf(i) === s.key);
    if (s.key !== "snoozed") mine.sort(byUrgency);
    return [{ key: s.key, label: s.label, hint: s.hint, items: mine }];
  }).filter((s) => s.items.length > 0);
}

/** Second line of a row: the kind of work, or the status of a task. */
export function kindLabel(item: ItemOut): string {
  if (item.work === "task" && typeof item.payload.status === "string") return item.payload.status;
  return item.kind_label;
}

/** Writes to the item's provider that it can offer; the backend says which apply to its current state. */
export type WriteAction = ItemAction;
/** The writes that are one confirmed click (no status to pick, no text to write). */
export type ConfirmAction = Exclude<WriteAction, "reply" | "set_status">;
const CONFIRM_ACTIONS: readonly string[] = ["approve", "merge", "rebase", "recreate", "retry_pipeline"];
export type Primary = Exclude<WriteAction, "set_status"> | "start_session" | "none";

/**
 * The one action of the Action column, the step that moves the item forward:
 * - a merge when it is possible (your approved MR, a green dependency update);
 * - someone else's MR: review it (a session); Approve stays in the menu, after you have read it, unless the
 *   review found nothing to report on its current head (``review_clean``): then Approve;
 * - a dependency update that is not green: rebase it, ask Renovate to recreate it when it conflicts, or retry its
 *   failed pipeline, else wait (for CI, or for Renovate);
 * - your MR behind its target: rebase; otherwise a session that does the work (fix, resolve, address);
 * - Notion: reply to a comment; a task's status has its own column, so its next step is a session.
 */
export function primaryAction(item: ItemOut): Primary {
  const { actions } = item;
  if (actions.includes("merge")) return "merge";
  if (item.kind === "review_requested") {
    if (!isBot(item)) return item.review_clean && actions.includes("approve") ? "approve" : "start_session";
    if (actions.includes("rebase")) return "rebase";
    if (actions.includes("recreate")) return "recreate";
    if (actions.includes("retry_pipeline")) return "retry_pipeline";
    return "none";
  }
  if (item.kind === "merge_conflict" && actions.includes("rebase")) return "rebase";
  if (actions.includes("reply")) return "reply";
  if (actions.includes("approve")) return "approve";
  return "start_session";
}

/** The write actions of an item other than its primary one: they go in the row menu and the details panel. */
export function secondaryActions(item: ItemOut): ConfirmAction[] {
  const primary = primaryAction(item);
  return item.actions.filter((a): a is ConfirmAction => a !== primary && CONFIRM_ACTIONS.includes(a));
}

/** What a session started from this item does, as a button label. */
export function sessionLabel(item: ItemOut): string {
  if (isBot(item)) return "Start session"; // a dependency update is merged or rebased, not reviewed
  return item.session_label || "Start session";
}

/** Head pipeline (or checks page) of a merge or pull request, when known. */
export function pipelineUrl(item: ItemOut): string | null {
  return typeof item.payload.pipeline_url === "string" ? item.payload.pipeline_url : null;
}

/** Changed files of a merge request ("1000+" comes as 1000), or null. */
export function filesOf(item: ItemOut): number | null {
  return typeof item.payload.files === "number" ? item.payload.files : null;
}

/** Rebase state of a merge or pull request, including projects where a merge commit is allowed despite being behind. */
export function rebaseNeeded(item: ItemOut): { needed: boolean; behind: number | null } | null {
  const p = item.payload;
  if (!("merge_status" in p) && !("behind" in p)) return null;
  const behind = typeof p.behind === "number" && Number.isInteger(p.behind) ? p.behind : null;
  return { needed: p.merge_status === "need_rebase" || (behind !== null && behind > 0), behind };
}

/** Where the MR branch stands against its target: conflicts first, then how far behind; null when unknown. */
export function branchState(item: ItemOut): { label: string; detail: string; warn: boolean } | null {
  const target = typeof item.payload.target_branch === "string" ? item.payload.target_branch : "the target";
  const rebase = rebaseNeeded(item);
  const behind = rebase?.behind ?? null;
  const commits = behind !== null ? `${behind} commit${behind === 1 ? "" : "s"} behind ${target}` : null;
  if (item.payload.conflicts === true) {
    return { label: "Conflicts", detail: `Conflicts with ${target}${commits ? `; ${commits}` : ""}`, warn: true };
  }
  if (!rebase) return null;
  if (!rebase.needed) return { label: "Up to date", detail: `Up to date with ${target}`, warn: false };
  return { label: behind !== null ? `${behind} behind` : "Rebase", detail: `Rebase needed${commits ? `: ${commits}` : ""}`, warn: true };
}

/** One problem of an MR branch against its target, for an icon beside the branch name. */
export interface BranchProblem {
  kind: "conflicts" | "rebase";
  detail: string;
}

/** What is wrong with the MR branch against its target, one entry per kind: conflicts, then rebase (behind). */
export function branchProblems(item: ItemOut): BranchProblem[] {
  const target = typeof item.payload.target_branch === "string" ? item.payload.target_branch : "the target";
  const rebase = rebaseNeeded(item);
  const problems: BranchProblem[] = [];
  if (item.payload.conflicts === true) problems.push({ kind: "conflicts", detail: `Conflicts with ${target}` });
  if (rebase?.needed) {
    const behind = rebase.behind;
    problems.push({
      kind: "rebase",
      detail: behind !== null ? `${behind} commit${behind === 1 ? "" : "s"} behind ${target}: rebase needed` : "Rebase needed",
    });
  }
  return problems;
}

/** The MR source branch name, null when unknown. */
export function sourceBranchOf(item: ItemOut): string | null {
  return typeof item.payload.source_branch === "string" && item.payload.source_branch ? item.payload.source_branch : null;
}

/** "Draft" from the code host's flag or the title prefix, and the title without it. */
export function draftOf(item: ItemOut): { draft: boolean; title: string } {
  const match = /^(draft:|\[draft\]|\(draft\))\s*/i.exec(item.title);
  return { draft: item.payload.draft === true || match !== null, title: match ? item.title.slice(match[0].length) : item.title };
}

/**
 * Who approved a merge or pull request, in the host's order: each one's full name when the host gave it
 * (``approver_names``, GitLab), else their username; none when unknown.
 */
export function approversOf(item: ItemOut): string[] {
  const users = item.payload.approved_by;
  const full = item.payload.approver_names;
  const names: Record<string, unknown> = full !== null && typeof full === "object" ? (full as Record<string, unknown>) : {};
  return Array.isArray(users)
    ? users.filter((u): u is string => typeof u === "string").map((u) => (typeof names[u] === "string" ? names[u] : u))
    : [];
}

export function labelsOf(item: ItemOut): string[] {
  return Array.isArray(item.payload.labels) ? item.payload.labels.filter((l): l is string => typeof l === "string") : [];
}

const TASK_ID = /\b[A-Z][A-Z0-9]+-\d+\b/g;

/** Task IDs written in a title, e.g. "feat: x (MRCV2-2223)". */
export function taskIdsIn(text: string): string[] {
  return [...new Set(text.match(TASK_ID) ?? [])];
}

/**
 * Items linked through a task ID, at no API cost: for a task, the merge requests that name it in their title;
 * for a merge request, the tasks it names.
 */
export function linkedItems(item: ItemOut, all: ItemOut[]): ItemOut[] {
  if (item.work === "task") {
    const id = typeof item.payload.task_id === "string" ? item.payload.task_id : null;
    return id ? all.filter((o) => o.work !== "task" && o.source !== item.source && taskIdsIn(o.title).includes(id)) : [];
  }
  const ids = taskIdsIn(item.title);
  return ids.length ? all.filter((o) => o.work === "task" && ids.includes(String(o.payload.task_id))) : [];
}

/** Placeholders a session prompt can use, filled from the item it starts from. */
export const PROMPT_FIELDS = ["url", "title", "ref", "page", "project", "task_id"] as const;

/** Instructions when no prompt is set for the item's kind. */
const FALLBACK_PROMPT = "{{title}}\n\n{{url}}";

/** A session prompt with the item's fields in place of ``{{url}}``, ``{{title}}`` and the others. */
export function fillPrompt(template: string, item: ItemOut): string {
  const values: Record<(typeof PROMPT_FIELDS)[number], string> = {
    url: item.url ?? "",
    title: item.title,
    ref: typeof item.payload.ref === "string" ? item.payload.ref : "",
    page: typeof item.payload.page === "string" ? item.payload.page : "",
    project: item.project ?? "",
    // A task's ID ("MRCV2-2191"), else the first one a merge request names in its title.
    task_id: typeof item.payload.task_id === "string" ? item.payload.task_id : (taskIdsIn(item.title)[0] ?? ""),
  };
  return template.replace(/\{\{\s*(\w+)\s*\}\}/g, (all, key: string) => (key in values ? values[key as keyof typeof values] : all)).trim();
}

/** The prompt that sessions from this kind of item start from, if one is set. */
export function promptFor(item: ItemOut, prompts: PromptOut[]): PromptOut | undefined {
  return prompts.find((p) => p.use_for === item.kind);
}

/** Workspace repository of the item: same remote first (main clone before worktrees), else same folder name. */
export function guessProject(item: ItemOut, repos: Repo[]): string {
  const project = item.project?.toLowerCase();
  if (!project) return "";
  const byRemote = repos.find((r) => r.remote?.toLowerCase() === project);
  if (byRemote) return byRemote.path;
  const name = project.split("/").pop();
  return repos.find((r) => !r.worktree && r.name.toLowerCase() === name)?.path ?? "";
}

/** The workspace checkout with the MR's source branch on it: same project, same branch; worktrees before the main clone. */
export function worktreeOf(item: ItemOut, repos: Repo[]): Repo | null {
  const project = item.project?.toLowerCase();
  const branch = sourceBranchOf(item);
  if (!project || !branch) return null;
  const matches = repos.filter((r) => r.remote?.toLowerCase() === project && r.branch === branch);
  return matches.find((r) => r.worktree) ?? matches[0] ?? null;
}

/** A session draft for the item: its kind's prompt filled in (Prompts), the repository it belongs to. */
export function runFromItem(item: ItemOut, repos: Repo[], prompts: PromptOut[] = []): RunIn {
  const prompt = fillPrompt(promptFor(item, prompts)?.body ?? FALLBACK_PROMPT, item);
  const ref = typeof item.payload.ref === "string" && item.tab === "code" ? `${item.payload.ref} ` : "";
  return {
    title: `${item.kind_label}: ${ref}${item.title}`.slice(0, 300),
    prompt,
    project_dir: guessProject(item, repos),
    cli: "claude",
    source_item_id: item.id,
  };
}

/** Function of a provider, as named in Integrations and in the inbox. */
export const FUNCTION_LABEL: Record<string, string> = { code_host: "Code", tasks: "Tasks", docs: "Documentation" };

/** "Code · GitLab", "Code · GitHub", "Tasks · Notion", "Documentation · Notion". */
export function providerTitle(p: { name: string; category: string }): string {
  const fn = FUNCTION_LABEL[p.category];
  return fn ? `${fn} · ${p.name}` : p.name;
}

/** A comment of a thread, as the provider reported it. */
export interface ThreadComment {
  author: string | null;
  at: string | null;
  text: string;
}

/** Every comment of the item's thread in full, oldest first; empty when the provider does not report one. */
export function threadOf(item: ItemOut): ThreadComment[] {
  const raw = item.payload.thread;
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((c: unknown) => {
    if (typeof c !== "object" || c === null) return [];
    const { author, at, text } = c as Record<string, unknown>;
    return [{
      author: typeof author === "string" ? author : null,
      at: typeof at === "string" ? at : null,
      text: typeof text === "string" ? text : "",
    }];
  });
}

/** The reply an agent drafted for the item, while the thread has not moved since; null without one. */
export function replyDraftOf(item: ItemOut): string | null {
  const draft = item.payload.draft;
  if (typeof draft !== "object" || draft === null) return null;
  const text = (draft as Record<string, unknown>).text;
  return typeof text === "string" && text.trim() ? text : null;
}

/** A message of the chat about a reply draft: your feedback, or a draft the agent saved. */
export interface DraftMessage {
  role: "user" | "agent";
  text: string;
  at: string | null;
}

/** The chat about the item's reply draft, oldest first; empty before any draft or feedback. */
export function draftChatOf(item: ItemOut): DraftMessage[] {
  const draft = item.payload.draft;
  if (typeof draft !== "object" || draft === null) return [];
  const raw = (draft as Record<string, unknown>).messages;
  if (!Array.isArray(raw)) return [];
  return raw.flatMap((m: unknown) => {
    if (typeof m !== "object" || m === null) return [];
    const { role, text, at } = m as Record<string, unknown>;
    if ((role !== "user" && role !== "agent") || typeof text !== "string") return [];
    return [{ role, text, at: typeof at === "string" ? at : null }];
  });
}

/**
 * Comments added to the item's thread after its latest run started, so after the prompt quoted the thread: a
 * draft that run saved no longer answers it (the inbox drops it). Zero without a run or comment times.
 */
export function commentsSinceRun(item: ItemOut): number {
  const started = item.run ? Date.parse(item.run.created_at) : NaN;
  if (Number.isNaN(started)) return 0;
  return threadOf(item).filter((c) => c.at !== null && Date.parse(c.at) > started).length;
}

/** An agent is drafting a reply to the item now (its run is queued or working). */
export function drafting(item: ItemOut): boolean {
  return item.run?.status === "queued" || item.run?.status === "running";
}
