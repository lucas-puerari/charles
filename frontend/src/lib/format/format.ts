// Number and time formatting shared by the console.

const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 });
const full = new Intl.NumberFormat("en");

export function formatCompact(n: number): string {
  return compact.format(n);
}

export function formatFull(n: number): string {
  return full.format(n);
}

export function formatShare(share: number): string {
  return `${(share * 100).toFixed(1)}%`;
}

export function formatCost(usd: number): string {
  return usd > 0 ? `$${usd.toFixed(2)}` : "-";
}

export function relativeTime(iso: string | null, now: Date = new Date()): string {
  if (!iso) return "-";
  const diff = Math.max(0, now.getTime() - new Date(iso).getTime()) / 1000;
  if (diff < 60) return "now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return `${Math.floor(diff / 86400)}d ago`;
}

/** Seconds from ``start`` to ``end``; null when either is missing or ``end`` comes first. */
export function spanSeconds(start: string | null, end: string | null): number | null {
  if (!start || !end) return null;
  const s = (new Date(end).getTime() - new Date(start).getTime()) / 1000;
  return Number.isFinite(s) && s >= 0 ? s : null;
}

/**
 * What to call a session: its title; else the first prompt typed in it (``fallback``, to show muted: it is
 * what you asked, not a title); else "Untitled session".
 */
export function sessionName(s: { title: string | null; first_prompt?: string | null }): { text: string; fallback: boolean } {
  if (s.title) return { text: s.title, fallback: false };
  if (s.first_prompt) return { text: s.first_prompt, fallback: true };
  return { text: "Untitled session", fallback: true };
}

// Where Charles puts a run's worktree inside its repository (``WORKTREES_MARK`` in the backend).
const WORKTREES_MARK = "/.charles/worktrees/";

/** The repository a session worked in: a run's worktree (``<repo>/.charles/worktrees/run-N``) counts as its repo. */
export function repoOf(path: string | null): string | null {
  if (!path) return null;
  const at = path.indexOf(WORKTREES_MARK);
  return at === -1 ? path : path.slice(0, at);
}

export function shortPath(path: string | null): string {
  if (!path) return "-";
  const parts = path.split("/").filter(Boolean);
  return parts.slice(-2).join("/") || path;
}

const FAMILY = /^claude-(opus|sonnet|haiku|fable)-(\d+)(?:[-.](\d+))?.*$/;

const GPT = /^gpt-\d/;

/**
 * Readable model name: "claude-opus-5-5" -> "Opus 5.5", "github-copilot/claude-sonnet-5.5" -> "Sonnet 5.5",
 * "openai-codex/gpt-6.2-sol" -> "GPT-6.2-Sol" (as codex names it).
 */
export function modelName(model: string | null): string {
  if (!model) return "-";
  const name = model.slice(model.lastIndexOf("/") + 1);
  if (GPT.test(name)) {
    return name
      .split("-")
      .map((part, i) => (i === 0 ? "GPT" : part.charAt(0).toUpperCase() + part.slice(1)))
      .join("-");
  }
  return name.replace(
    FAMILY,
    (_all, family: string, major: string, minor: string | undefined) =>
      `${family.charAt(0).toUpperCase()}${family.slice(1)} ${major}${minor ? `.${minor}` : ""}`,
  );
}

/** Time until a future moment: "in 5m", "in 2h", "in 3d"; "due" once it has passed. */
export function untilTime(iso: string | null, now: Date = new Date()): string {
  if (!iso) return "-";
  const diff = (new Date(iso).getTime() - now.getTime()) / 1000;
  if (diff <= 0) return "due";
  if (diff < 3600) return `in ${Math.max(1, Math.round(diff / 60))}m`;
  if (diff < 86400) return `in ${Math.round(diff / 3600)}h`;
  return `in ${Math.round(diff / 86400)}d`;
}

/**
 * Up to two initials of a person's name or username: "mario.rossi" and "Mario Rossi" are "MR", "puerari" is "P".
 * Words are split on spaces, dots, dashes and underscores; an empty name is "?".
 */
export function initials(name: string): string {
  const words = name.split(/[\s._-]+/).filter(Boolean);
  const first = words[0] ?? "";
  const last = words.slice(1).at(-1) ?? ""; // none for a single word
  return (first.charAt(0) + last.charAt(0)).toUpperCase() || "?";
}
