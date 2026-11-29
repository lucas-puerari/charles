"use client";

import { useQuery } from "@tanstack/react-query";

import {
  api,
  type AgentCliStatus,
  type EditorStatus,
  type GitStatus,
  type Profile,
  type ProviderOut,
  type TerminalStatus,
  type WorkspaceOut,
} from "@/lib/api";
import { providerTitle } from "@/lib/items";

/**
 * Where a setting stands, the same three words on every card:
 * - ready: everything it needs is there;
 * - missing: it is on (or required) and something is still to do;
 * - off: switched off or none chosen, a choice and not a problem.
 */
export type SetupState = "ready" | "missing" | "off";

export const entryPointState = (ws: WorkspaceOut): SetupState => (ws.folders.length > 0 ? "ready" : "missing");
export const terminalState = (t: TerminalStatus): SetupState => (t.ready ? "ready" : "missing");
export const gitState = (g: GitStatus): SetupState => (g.ready ? "ready" : "missing");
export const editorState = (e: EditorStatus): SetupState => (e.selected === null ? "off" : e.ready ? "ready" : "missing");
export const profileState = (p: Profile): SetupState => (p.name !== "" && p.language !== "" ? "ready" : "missing");

export function agentCliState(c: AgentCliStatus): SetupState {
  if (!c.enabled) return "off";
  return c.installed && c.configured ? "ready" : "missing";
}

/** A provider that is on but does not sync yet still needs something; off is off, whatever it would need. */
export function providerState(p: ProviderOut): SetupState {
  if (!p.enabled) return "off";
  return p.active ? "ready" : "missing";
}

/** The setup pages and their tabs, as their URLs name them. */
export type SetupPage = "integrations" | "preferences";

/** The Integrations tab each provider category goes under. */
export const PROVIDER_TAB = { docs: "docs", tasks: "tasks", code_host: "code" } as const;

/** One setting a page can point to: where it lives, and the URL that opens it there. */
export interface SetupItem {
  /** The card's id: unique across the setup pages. */
  card: string;
  title: string;
  page: SetupPage;
  /** The tab it is under, when its page has tabs. */
  tab?: string;
  state: SetupState;
  /** What is still to do, in a few words, while it is missing. */
  problem?: string;
}

/** The first unmet requirement of a tool Charles runs (tmux, git), as its card words it. */
export function toolProblem(name: string, t: TerminalStatus | GitStatus): string {
  if (!t.installed) return `${name} not installed`;
  return `${t.version ?? name}: update to ${t.min_version} or later`;
}

export function agentCliProblem(c: AgentCliStatus): string {
  return c.installed ? "No credentials found" : "Not installed";
}

/** Why a provider that is on does not sync: the CLI, the login, its settings, else it has not synced yet. */
export function providerProblem(p: ProviderOut): string {
  const st = p.cli_status;
  if (!st.installed) return `${p.cli} not installed`;
  if (!st.authenticated) return `Not logged in to ${p.cli}`;
  return p.config_problem ?? "Not synced yet";
}

export function profileProblem(p: Profile): string {
  return p.name === "" ? "Name missing" : "Reply language missing";
}

export function editorProblem(e: EditorStatus): string {
  const picked = e.editors.find((x) => x.key === e.selected);
  return `${picked?.name ?? "The editor"} not found`;
}

/** The URL of a setup page opened on one tab, and on one card when given (scrolled to and outlined). */
export function setupUrl(page: SetupPage, tab?: string, card?: string): string {
  const params = new URLSearchParams();
  if (tab) params.set("tab", tab);
  if (card) params.set("card", card);
  const query = params.toString();
  return query ? `/${page}?${query}` : `/${page}`;
}

/** Where to fix one item. */
export const itemUrl = (item: SetupItem) => setupUrl(item.page, item.tab, item.card);

/** The workspace folders: sessions only start inside them. */
export const ENTRY_POINT_URL = setupUrl("integrations", "system", "entry-point");

const AGENT_NAMES: Record<string, string> = { claude: "Claude Code", codex: "Codex", opencode: "opencode", pi: "pi" };
export const agentName = (cli: string) => AGENT_NAMES[cli] ?? cli;

/**
 * These checks run CLIs on the server: read once here, never polled nor re-read on focus. The cards on the setup
 * pages poll and check again on the same keys, so what they read updates this list too.
 */
const ONCE = { refetchInterval: false, refetchOnWindowFocus: false } as const;

/**
 * Every setting with a state, from the same queries (and cache) as their cards, in page and tab order.
 * Only what has loaded is listed: nothing is reported missing before it is known. `loaded`: every query answered;
 * `failed`: one of them could not be read, so what is listed may not be all.
 */
export function useSetupItems(): { items: SetupItem[]; loaded: boolean; failed: boolean } {
  // The same keys as the cards, so the cards and this list read one cache.
  const workspace = useQuery({ queryKey: ["workspace"], queryFn: api.workspace, ...ONCE });
  const terminal = useQuery({ queryKey: ["terminal"], queryFn: api.terminalStatus, ...ONCE });
  const git = useQuery({ queryKey: ["git"], queryFn: api.gitStatus, ...ONCE });
  const editor = useQuery({ queryKey: ["editor"], queryFn: api.editor, ...ONCE });
  const clis = useQuery({ queryKey: ["run-cli-status"], queryFn: api.runCliStatus, ...ONCE });
  const providers = useQuery({ queryKey: ["providers"], queryFn: api.providers });
  const profile = useQuery({ queryKey: ["profile"], queryFn: api.profile, ...ONCE });

  const items: SetupItem[] = [];
  const system = (card: string, title: string, state: SetupState, problem: () => string) =>
    items.push({ card, title, page: "integrations", tab: "system", state, ...(state === "missing" && { problem: problem() }) });
  if (workspace.data) system("entry-point", "Entry point", entryPointState(workspace.data), () => "No workspace folder");
  if (terminal.data) system("terminal", "Terminal", terminalState(terminal.data), () => toolProblem("tmux", terminal.data));
  if (git.data) system("git", "Git", gitState(git.data), () => toolProblem("git", git.data));
  if (editor.data) system("editor", "Editor", editorState(editor.data), () => editorProblem(editor.data));
  for (const c of clis.data ?? []) {
    const state = agentCliState(c);
    items.push({
      card: c.cli,
      title: agentName(c.cli),
      page: "integrations",
      tab: "agents",
      state,
      ...(state === "missing" && { problem: agentCliProblem(c) }),
    });
  }
  for (const category of ["docs", "tasks", "code_host"] as const) {
    const found = providers.data?.find((c) => c.key === category);
    for (const p of found?.providers ?? []) {
      const state = providerState(p);
      items.push({
        card: p.kind,
        title: providerTitle(p),
        page: "integrations",
        tab: PROVIDER_TAB[category],
        state,
        ...(state === "missing" && { problem: providerProblem(p) }),
      });
    }
  }
  if (profile.data) {
    const state = profileState(profile.data);
    items.push({ card: "profile", title: "Profile", page: "preferences", state, ...(state === "missing" && { problem: profileProblem(profile.data) }) });
  }
  const queries = [workspace, terminal, git, editor, clis, providers, profile];
  return { items, loaded: queries.every((q) => !q.isPending), failed: queries.some((q) => q.isError) };
}

/** What still needs doing: the items in the `missing` state. */
export const missingOf = (items: SetupItem[]) => items.filter((i) => i.state === "missing");
