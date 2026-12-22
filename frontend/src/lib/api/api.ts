// Thin client for the platform API. Same origin: the HttpOnly cookie set when the
// page is served authenticates every call.

import { periodQuery, type Period } from "@/lib/insights";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
  }
}

export interface SessionOut {
  id: number;
  cli: string;
  external_id: string;
  project_dir: string | null;
  title: string | null;
  model: string | null;
  status: string;
  online: boolean;
  origin: string;
  started_at: string | null;
  last_event_at: string | null;
  turns: number;
  requests: number;
  tokens_in: number;
  tokens_out: number;
  cache_read: number;
  cache_write: number;
  cost: number;
  /** Tokens the last request sent: how full the context is now (0 until a request is seen). */
  context_tokens: number;
  /** How many tokens the model's context holds, from the CLIs' model catalogs; null when unknown. */
  context_window: number | null;
  resume_command: string | null;
  /** ``online`` while the session's CLI process runs. */
  activity: "online" | "offline";
  /** Runs in Charles' terminal: the console can answer it and end it. Otherwise the console only reads it. */
  controllable: boolean;
  /** ``manual``: a person started it; ``automatic``: a schedule or a script did. */
  trigger: "manual" | "automatic";
  /** ``internal``: Charles started it (inbox, schedule); ``external``: a terminal or a tool outside Charles. */
  source: "internal" | "external";
  /** The schedule whose run started the session, if any. */
  schedule_id: number | null;
  /** Only when it has no title: the first prompt typed in it, read from the CLI's files (never stored). */
  first_prompt?: string | null;
}

/** One step of a conversation, read on demand from the CLI's own files (Charles stores none of it). */
export interface ConversationEntry {
  kind: "user" | "assistant" | "thinking" | "tool_call" | "tool_result" | "system";
  ts: string | null;
  text: string;
  tool: string | null;
  is_error: boolean;
  truncated: boolean;
}

export interface ConversationPage {
  items: ConversationEntry[];
  total: number;
  /** false when the transcript cannot be read (moved, deleted, unknown CLI): ``reason`` says why. */
  available: boolean;
  reason: string | null;
}

export interface SessionPage {
  items: SessionOut[];
  total: number;
}

export interface CliStatus {
  installed: boolean;
  path: string | null;
  version: string | null;
  authenticated: boolean;
  account: string | null;
  error: string | null;
  hosts: string[];
  checked_at: string | null;
}

export interface ProviderOut {
  kind: string;
  name: string;
  category: string;
  cli: string;
  description: string;
  install_hint: string;
  login_hint: string;
  cli_status: CliStatus;
  config: Record<string, unknown>;
  config_problem: string | null;
  enabled: boolean;
  active: boolean;
  poll_seconds: number;
  last_sync_at: string | null;
  last_error: string | null;
  open_items: number;
  rate_limit: string | null;
  rate_used: number;
  rate_env: string;
  brand: string;
  /** What it reads (a host, a database, a page), once chosen or learned at login. */
  workspace: string | null;
}

/** What a session in Charles' terminal shows now, with the numbered options on it (read now, never stored). */
export interface SessionScreen {
  text: string;
  options: { number: number; label: string; detail: string | null }[];
}

/** A file a session changed: lines added and removed, and its diff from the first hunk on (null: binary or too large). */
export interface FileChangeOut {
  path: string;
  status: "added" | "modified" | "deleted";
  added: number;
  removed: number;
  binary: boolean;
  patch: string | null;
}

/**
 * What a session changed in its folder, read with git now and never stored. ``base``: ``run`` against the commit
 * its run started from, ``head`` against the last commit (uncommitted changes only).
 */
export interface ChangesOut {
  available: boolean;
  reason: string | null;
  base: "run" | "head" | null;
  files: FileChangeOut[];
  /** More files changed than the console lists. */
  truncated: boolean;
}

/** tmux on this machine, which Charles needs: runs and ``charles run`` sessions live in it. */
export interface TerminalStatus {
  installed: boolean;
  path: string | null;
  version: string | null;
  min_version: string;
  supported: boolean;
  ready: boolean;
  terminals: number;
}

/** A code editor Charles knows; ``path``: its command or macOS app, when installed. */
export interface EditorOut {
  key: string;
  name: string;
  cli: string;
  installed: boolean;
  path: string | null;
}

/** The editor local folders open in: ``ready`` when one is picked and installed. */
export interface EditorStatus {
  selected: string | null;
  ready: boolean;
  editors: EditorOut[];
}

/** git on this machine: runs of a git project work in their own worktree. */
export interface GitStatus {
  installed: boolean;
  path: string | null;
  version: string | null;
  min_version: string;
  supported: boolean;
  ready: boolean;
}

export interface AgentCliStatus {
  cli: string;
  /** Turned on in Charles: off, its sessions are never read and it is never started (nor probed). */
  enabled: boolean;
  installed: boolean;
  configured: boolean;
  path: string | null;
}

export interface ProviderCategory {
  key: string;
  label: string;
  providers: ProviderOut[];
}

export interface ProviderPatch {
  enabled?: boolean;
  config?: Record<string, unknown>;
  poll_seconds?: number;
}

export interface NotionProperty {
  name: string;
  type: "status" | "select" | "people";
  options: string[];
}

/** Writes the backend offers for an item in its current state (``AttentionItem.actions`` in ``charles.modules.inbox``). */
export type ItemAction = "approve" | "merge" | "rebase" | "recreate" | "retry_pipeline" | "reply" | "set_status";

export interface ItemOut {
  id: number;
  source: string;
  kind: string;
  title: string;
  url: string | null;
  project: string | null;
  state: string;
  snooze_until: string | null;
  payload: Record<string, unknown>;
  first_seen_at: string;
  updated_at: string;
  run: RunOut | null;
  /** Its latest run reviewed the current head and found nothing to report: Approve is the next step. */
  review_clean: boolean;
  actions: ItemAction[];
  unread: boolean;
  /** How the item reads, from the provider catalog and its adapter: the console never names a provider. */
  source_name: string;
  brand: string | null;
  kind_label: string;
  session_label: string;
  /** Lower is more urgent. */
  urgency: number;
  /** What it asks of you: fix or merge your own work, review, answer, work on a task, or other assigned work. */
  work: ItemWork;
  tab: "code" | "tasks" | "mentions";
  blocking: boolean;
  /** "!12", "#7", "MRCV2-3" */
  short_ref: string | null;
  /** The items of one merge or pull request share it (one row); null: a row of its own. */
  group_key: string | null;
}

export type ItemWork = "author" | "reviewer" | "reply" | "task" | "assigned";

/** A kind of inbox item, as the providers report it. */
export interface ItemKindOut {
  key: string;
  label: string;
  session_label: string;
}

/** Usage summed over a grouping ``key`` (a project, CLI, model, or the whole period). Cost is API-equivalent. */
export interface UsageRow {
  key: string;
  sessions: number;
  requests: number;
  turns: number;
  tokens_in: number;
  tokens_out: number;
  cache_read: number;
  cache_write: number;
  cost: number;
}

/** Usage on one local day (``day`` is its ISO date). */
export interface DailyUsage extends UsageRow {
  day: string;
}

/** A session ranked by context re-read (cache read) in the period; ``share`` of the period's total. */
export interface TopSessionOut {
  id: number;
  cli: string;
  title: string | null;
  project_dir: string | null;
  turns: number;
  requests: number;
  cache_read: number;
  share: number;
  /** First to last activity; null until both are known. */
  seconds: number | null;
}

/** Runs created on one local day, by how they ended. */
export interface RunDayOut {
  day: string;
  done: number;
  failed: number;
}

/** Runs of one agent ("No agent" for runs started without one); cost of their sessions, each once. */
export interface RunGroupOut {
  key: string;
  runs: number;
  failed: number;
  cost: number;
  median_seconds: number | null;
}

/** Runs made with one version of a prompt. */
export interface PromptVersionRunsOut {
  prompt: string;
  version: number;
  runs: number;
  failed: number;
}

export interface FailedRunOut {
  id: number;
  title: string;
  agent: string | null;
  finished_at: string | null;
  result: string | null;
  /** Claimed to finished: how long it ran, not counting the wait in the queue. */
  seconds: number | null;
}

export interface RunInsightsOut {
  runs: number;
  done: number;
  failed: number;
  /** Queued or running now. */
  active: number;
  scheduled: number;
  cost: number;
  median_seconds: number | null;
  median_wait_seconds: number | null;
  daily: RunDayOut[];
  by_agent: RunGroupOut[];
  by_prompt: PromptVersionRunsOut[];
  recent_failures: FailedRunOut[];
}

/** Inbox items of one kind: arrived and resolved in the period, not done now. */
export interface KindFlowOut {
  kind: string;
  arrived: number;
  resolved: number;
  open: number;
}

export interface InboxInsightsOut {
  arrived: number;
  resolved: number;
  open: number;
  /** From when Charles first saw an item to when it left the inbox, not to when you acted on it. */
  median_open_seconds: number | null;
  by_kind: KindFlowOut[];
}

export interface DecisionInsightsOut {
  asked: number;
  resolved: number;
  open: number;
  median_resolve_seconds: number | null;
}

export type StepCategory = "prompt" | "read" | "edit" | "test" | "git" | "provider" | "shell" | "agent" | "other";

/** One step of a run: a prompt the person typed or a tool call, and whether and how it failed. */
export interface StepOut {
  category: StepCategory;
  failed: boolean;
  /** What failed, the same across runs (paths, ids and numbers replaced); only on failed steps. */
  signature: string | null;
}

/** How one agent's runs went step by step. */
export interface AgentPatternsOut {
  agent: string;
  runs: number;
  median_steps: number;
  steps: number;
  failed_steps: number;
  /** Runs where the same failure came back. */
  repeated_failures: number;
  /** Runs where a failure was followed by a prompt: someone stepped in. */
  handed_back: number;
  /** Runs that went through edit-then-check cycles three times or more. */
  fix_loops: number;
}

export interface FailureSignatureOut {
  signature: string;
  count: number;
  runs: number;
  agents: string[];
  last_run_id: number;
}

export interface RunTrajectoryOut {
  id: number;
  title: string;
  agent: string | null;
  status: string;
  finished_at: string | null;
  /** Claimed to finished, as for a failed run. */
  seconds: number | null;
  session_id: number;
  /** All the run's steps; ``steps`` lists the first ones. */
  total: number;
  steps: StepOut[];
}

/** ``GET /api/insights/trajectories``: step patterns of the period's runs that ended. */
export interface TrajectoriesOut {
  runs: number;
  /** Runs whose conversation could not be read: gone, or from a CLI turned off. */
  unreadable: number;
  by_agent: AgentPatternsOut[];
  signatures: FailureSignatureOut[];
  recent: RunTrajectoryOut[];
}

/** ``GET /api/insights``: the local days ``start`` to ``end`` (``days`` of them), and as many before as ``previous``. */
export interface InsightsOut {
  start: string;
  end: string;
  days: number;
  totals: UsageRow;
  previous: UsageRow;
  online: number;
  daily: DailyUsage[];
  by_project: UsageRow[];
  by_cli: UsageRow[];
  by_model: UsageRow[];
  top_sessions: TopSessionOut[];
  runs: RunInsightsOut;
  inbox: InboxInsightsOut;
  decisions: DecisionInsightsOut;
}

/** A line of a proposal's chat: what the user answered, or the final message of the agent's session. */
export interface ProposalMessage {
  /** "charles": Charles closed it (its item left the inbox). */
  role: "agent" | "user" | "charles";
  text: string;
  at: string;
  option?: number | null;
  run_id?: number;
  /** The run stopped because its CLI hit a usage limit: nothing acted on the answer before it. */
  usage_limit?: boolean;
  /** The message that closed it: who closed it and why ("Declined." when the user wrote nothing). */
  closed?: boolean;
  /** The agent parked it: "Waiting on: <who must do what>". */
  waiting?: boolean;
}

/** An option of a proposal: a short label, and what choosing it means. */
export interface ProposalOption {
  label: string;
  detail: string | null;
}

/**
 * A decision an agent left to the user, with options (``recommended`` from 1) and the chat about it.
 * ``gitlab``: a merge request thread (``url`` is the thread). ``run``: anything else a Charles run needs decided;
 * ``ref`` is the inbox item it works on, or ``run-<id>`` with none, and ``url`` an optional link.
 */
export interface ProposalOut {
  id: number;
  /** The provider whose thread it is about ("gitlab", "github"), or "run". */
  kind: string;
  /** Name and brand of that provider, or of the inbox item's; null for a run's own decision. */
  source_name: string | null;
  brand: string | null;
  ref: string;
  project: string;
  url: string | null;
  title: string;
  reason: string;
  options: ProposalOption[];
  recommended: number | null;
  /** Source and kind of the inbox item it belongs to, open or not; null for a run with no item. */
  source: string | null;
  item_kind: string | null;
  /** waiting: what is left belongs to someone else (a merge, a release); nothing to decide meanwhile. */
  status: "open" | "answered" | "waiting" | "resolved";
  messages: ProposalMessage[];
  run: RunOut | null;
  created_at: string;
  updated_at: string;
  /** When it was closed (null while active). */
  resolved_at?: string | null;
}

/** How agents refer to you, and the language of the replies they leave in Charles. */
export interface Profile {
  name: string;
  language: string;
}

export interface RunOut {
  id: number;
  cli: string | null;
  status: "queued" | "running" | "done" | "failed";
  session_id: number | null;
  agent_id: number | null;
  prompt_id: number | null;
  prompt_version: number | null;
  created_at: string;
  finished_at: string | null;
  result: string | null;
}

export interface RunIn {
  title: string;
  prompt: string;
  project_dir: string;
  cli: string;
  source_item_id?: number | null;
  agent_id?: number | null;
}

/** A named prompt; agents point to one, so editing it changes all of them. */
export interface PromptIn {
  name: string;
  body: string;
  /** Inbox item kind whose sessions start from this prompt, or null. */
  use_for?: string | null;
}

export interface PromptOut extends PromptIn {
  id: number;
  use_for: string | null;
  used_by: string[];
  /**
   * The prompts that include this one (``{{> name}}``): a shared block. Missing from a platform older than the
   * console (``make dev`` reloads the console before the platform restarts).
   */
  included_by?: string[];
  version: number;
  created_at: string;
  updated_at: string;
}

/** One saved version of a prompt; ``reason`` says which version a restore brought back. */
export interface RevisionOut {
  version: number;
  name: string;
  body: string;
  reason: string | null;
  created_at: string;
}

/** The longest prompt the API accepts. */
export const PROMPT_MAX = 20000;

/** An agent: a prompt for a CLI, not bound to a repository. */
export interface AgentIn {
  name: string;
  cli: string;
  prompt_id: number;
  /** null: the CLI's default model. */
  model: string | null;
  /** Reasoning effort level; null: the CLI's default. */
  effort: string | null;
  /** Permission rules its runs use without asking, e.g. "Bash(git:*)" (claude only). */
  allowed_tools: string[];
}

/** The effort levels a CLI takes, lowest first; ``custom``: other (provider-specific) words work too. */
export interface EffortOut {
  cli: string;
  levels: string[];
  custom: boolean;
}

/** A model an agent CLI can run, as listed by that CLI (or seen in past sessions). */
export interface ModelOut {
  id: string;
  label: string;
  provider: string | null;
}

export interface AgentOut extends AgentIn {
  id: number;
  prompt_name: string;
  created_at: string;
  updated_at: string;
}

/** An agent run every N minutes or daily at a local time, across the repositories of the workspace. */
export interface ScheduleIn {
  agent_id: number;
  every_minutes: number | null;
  daily_at: string | null;
  enabled: boolean;
  /** Active hours of an interval, ``HH:MM`` local (both or neither; the end is excluded). */
  active_from: string | null;
  active_to: string | null;
  /** Monday to Friday only. */
  weekdays_only: boolean;
  /** A shell command whose output says what the agent works on: a time when it prints the same is skipped. */
  change_command: string | null;
  /** How long each run may take, in minutes (5 to 1440): past it, Charles closes the run as failed. None: no limit. */
  max_run_minutes: number | null;
}

export interface ScheduleOut extends ScheduleIn {
  id: number;
  agent_name: string;
  next_run_at: string | null;
  /** When it last fired, and when it last skipped a time because nothing changed. */
  fired_at: string | null;
  skipped_at: string | null;
  created_at: string;
  updated_at: string;
  last_run: RunOut | null;
  runs: number;
  failed_runs: number;
}

export interface InboxOut {
  items: ItemOut[];
  snoozed: ItemOut[];
  sessions: SessionOut[];
}

export interface Repo {
  path: string;
  name: string;
  remote: string | null;
  worktree: boolean;
  /** Checked out; null when detached or unreadable. */
  branch: string | null;
}

export interface WorkspaceOut {
  folders: string[];
  repos: Repo[];
}

/** A checkout (main or a git worktree of one) or a workspace folder, with its sessions. */
export interface ProjectOut {
  /** As the sessions recorded it (what ``api.sessions({ project })`` matches), else as found on disk. */
  path: string;
  name: string;
  /**
   * A repository's ``main`` checkout or a ``worktree`` of it; a ``workspace`` folder itself (agents' runs work across
   * its repositories there); else a ``folder`` that is no git checkout, or ``missing`` once it is gone.
   */
  kind: "main" | "worktree" | "workspace" | "folder" | "missing";
  /** A worktree's main checkout, when known. */
  main: string | null;
  remote: string | null;
  branch: string | null;
  /** The folder lies in a workspace folder, or is one. */
  in_workspace: boolean;
  sessions: number;
  running: number;
  needs_you: number;
  last_activity: string | null;
  /** In the period asked for, as Analytics counts a project's cost. */
  cost: number;
}

export interface BrowseOut {
  path: string;
  parent: string | null;
  dirs: string[];
  is_repo: boolean;
}

export async function getJson<T>(path: string, fetcher: typeof fetch = fetch): Promise<T> {
  return requestJson<T>("GET", path, undefined, fetcher);
}

let sessionRequest: Promise<unknown> | null = null;

/** Dev server only: get the platform's session cookie through the /charles-session proxy (once). */
export function ensureDevSession(fetcher: typeof fetch = fetch): Promise<unknown> {
  sessionRequest ??= fetcher("/charles-session", { credentials: "same-origin" })
    .then((res) => {
      if (!res.ok) throw new Error(`Could not establish the local session (${res.status})`);
      return res;
    })
    .catch((error: unknown) => {
      sessionRequest = null; // A failed bootstrap must be retried when the backend becomes available.
      throw error;
    });
  return sessionRequest;
}

export async function requestJson<T>(
  method: string,
  path: string,
  body?: unknown,
  fetcher: typeof fetch = fetch,
): Promise<T> {
  const send = () =>
    fetcher(path, {
      method,
      credentials: "same-origin",
      headers: { Accept: "application/json", ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  let res = await send();
  if (res.status === 401 && process.env.NODE_ENV === "development") {
    sessionRequest = null; // The backend may have restarted with a different token.
    await ensureDevSession(fetcher);
    res = await send();
  }
  if (!res.ok) {
    let detail = res.statusText;
    let code: string | undefined;
    try {
      const body = (await res.json()) as { detail?: unknown; code?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      if (typeof body.code === "string") code = body.code;
    } catch {
      // non-JSON error body: keep the status text
    }
    throw new ApiError(detail, res.status, code);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  sessions: (params: { online?: boolean; limit?: number; project?: string } = {}, fetcher: typeof fetch = fetch) => {
    const q = new URLSearchParams({ limit: String(params.limit ?? 100) });
    if (params.online !== undefined) q.set("online", String(params.online));
    if (params.project) q.set("project", params.project);
    return getJson<SessionPage>(`/api/sessions?${q}`, fetcher);
  },
  session: (id: number) => getJson<SessionOut>(`/api/sessions/${id}`),
  conversation: (id: number, offset = 0, limit = 200) =>
    getJson<ConversationPage>(`/api/sessions/${id}/conversation?offset=${offset}&limit=${limit}`),
  sendSessionInput: (id: number, body: { choice?: number; text?: string }) =>
    requestJson<undefined>("POST", `/api/sessions/${id}/input`, body),
  closeSession: (id: number) => requestJson<undefined>("POST", `/api/sessions/${id}/close`),
  sessionScreen: (id: number) => getJson<SessionScreen>(`/api/sessions/${id}/screen`),
  sessionChanges: (id: number) => getJson<ChangesOut>(`/api/sessions/${id}/changes`),
  terminalStatus: () => getJson<TerminalStatus>("/api/terminal"),
  gitStatus: () => getJson<GitStatus>("/api/git"),
  editor: () => getJson<EditorStatus>("/api/editor"),
  setEditor: (editor: string | null) => requestJson<EditorStatus>("PUT", "/api/editor", { editor }),
  openInEditor: (path: string) => requestJson<undefined>("POST", "/api/editor/open", { path }),
  inbox: () => getJson<InboxOut>("/api/inbox"),
  itemDone: (id: number) => requestJson<ItemOut>("POST", `/api/inbox/${id}/done`),
  itemSnooze: (id: number, until: Date) =>
    requestJson<ItemOut>("POST", `/api/inbox/${id}/snooze`, { until: until.toISOString() }),
  itemUnsnooze: (id: number) => requestJson<ItemOut>("POST", `/api/inbox/${id}/unsnooze`),
  itemsSeen: (ids: number[], seen = true) => requestJson<undefined>("POST", "/api/inbox/seen", { ids, seen }),
  itemAction: (id: number, action: string, body: { status?: string; text?: string } = {}) =>
    requestJson<ItemOut>("POST", `/api/inbox/${id}/actions/${action}`, body),
  /** Draft a reply; again from ``current`` (the reply box, your edits included) with ``feedback`` on what to change. */
  draftReply: (id: number, body: { current?: string; feedback?: string } = {}) =>
    requestJson<ItemOut>("POST", `/api/inbox/${id}/draft`, body),
  proposals: () => getJson<ProposalOut[]>("/api/proposals"),
  /** Decisions already taken on the item ``ref``, newest first. */
  closedProposals: (ref: string) => getJson<ProposalOut[]>(`/api/proposals?closed=true&ref=${encodeURIComponent(ref)}`),
  answerProposal: (id: number, body: { option?: number; text?: string }) =>
    requestJson<ProposalOut>("POST", `/api/proposals/${id}/answer`, body),
  /** Close a proposal as the user: no session starts; ``summary`` (why) goes into its chat. */
  dismissProposal: (id: number, summary?: string) =>
    requestJson<ProposalOut>("POST", `/api/proposals/${id}/resolve`, { by: "user", ...(summary && { summary }) }),
  profile: () => getJson<Profile>("/api/profile"),
  setProfile: (body: Profile) => requestJson<Profile>("PUT", "/api/profile", body),
  providers: () => getJson<ProviderCategory[]>("/api/providers"),
  updateProvider: (kind: string, body: ProviderPatch) => requestJson<ProviderOut>("PATCH", `/api/providers/${kind}`, body),
  checkProvider: (kind: string) => requestJson<ProviderOut>("POST", `/api/providers/${kind}/check`),
  syncProvider: (kind: string) => requestJson<ProviderOut>("POST", `/api/providers/${kind}/sync`),
  notionSources: () => getJson<{ id: string; title: string }[]>("/api/providers/notion/sources"),
  notionPages: (q: string) => getJson<{ id: string; title: string; url: string }[]>(`/api/providers/notion/pages?q=${encodeURIComponent(q)}`),
  itemStatuses: (id: number) => getJson<string[]>(`/api/inbox/${id}/statuses`),
  itemKinds: () => getJson<ItemKindOut[]>("/api/providers/item-kinds"),
  projects: (days = 30) => getJson<ProjectOut[]>(`/api/projects?days=${days}`),
  insights: (period: Period) => getJson<InsightsOut>(`/api/insights?${periodQuery(period)}`),
  trajectories: (period: Period) => getJson<TrajectoriesOut>(`/api/insights/trajectories?${periodQuery(period)}`),
  notionSource: (id: string) => getJson<NotionProperty[]>(`/api/providers/notion/sources/${id}`),
  startRun: (body: RunIn) => requestJson<RunOut>("POST", "/api/runs", body),
  runClis: () => getJson<string[]>("/api/runs/clis"),
  runCliStatus: () => getJson<AgentCliStatus[]>("/api/runs/cli-status"),
  setCliEnabled: (cli: string, enabled: boolean) =>
    requestJson<AgentCliStatus[]>("PUT", `/api/runs/clis/${encodeURIComponent(cli)}`, { enabled }),
  runEfforts: () => getJson<EffortOut[]>("/api/runs/efforts"),
  runModels: (cli: string) => getJson<ModelOut[]>(`/api/runs/models?cli=${encodeURIComponent(cli)}`),
  prompts: () => getJson<PromptOut[]>("/api/prompts"),
  createPrompt: (body: PromptIn) => requestJson<PromptOut>("POST", "/api/prompts", body),
  updatePrompt: (id: number, body: PromptIn) => requestJson<PromptOut>("PUT", `/api/prompts/${id}`, body),
  promptRevisions: (id: number) => getJson<RevisionOut[]>(`/api/prompts/${id}/revisions`),
  restorePrompt: (id: number, version: number) => requestJson<PromptOut>("POST", `/api/prompts/${id}/revisions/${version}/restore`),
  deletePrompt: (id: number) => requestJson<undefined>("DELETE", `/api/prompts/${id}`),
  agents: () => getJson<AgentOut[]>("/api/agents"),
  createAgent: (body: AgentIn) => requestJson<AgentOut>("POST", "/api/agents", body),
  updateAgent: (id: number, body: AgentIn) => requestJson<AgentOut>("PUT", `/api/agents/${id}`, body),
  deleteAgent: (id: number) => requestJson<undefined>("DELETE", `/api/agents/${id}`),
  schedules: () => getJson<ScheduleOut[]>("/api/schedules"),
  createSchedule: (body: ScheduleIn) => requestJson<ScheduleOut>("POST", "/api/schedules", body),
  updateSchedule: (id: number, body: ScheduleIn) => requestJson<ScheduleOut>("PUT", `/api/schedules/${id}`, body),
  deleteSchedule: (id: number) => requestJson<undefined>("DELETE", `/api/schedules/${id}`),
  /** Queue a run of the schedule now, paused or not; its next time stays. 409 while one of its runs is active. */
  runSchedule: (id: number) => requestJson<ScheduleOut>("POST", `/api/schedules/${id}/run`),
  workspace: () => getJson<WorkspaceOut>("/api/workspace"),
  setWorkspace: (folders: string[]) => requestJson<WorkspaceOut>("PUT", "/api/workspace", { folders }),
  browse: (path: string) => getJson<BrowseOut>(`/api/workspace/browse?path=${encodeURIComponent(path)}`),
};
