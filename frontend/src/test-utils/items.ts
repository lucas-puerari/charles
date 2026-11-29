import type { ItemOut, ItemWork, PromptOut } from "@/lib/api";

type Presentation = Pick<
  ItemOut,
  "source_name" | "brand" | "kind_label" | "session_label" | "urgency" | "work" | "tab" | "blocking" | "short_ref" | "group_key" | "review_clean"
>;

/** The backend catalog, as the API reads it out: label, session button, urgency, work, tab, blocking. */
const KINDS: Record<string, [string, string, number, ItemWork, ItemOut["tab"], boolean]> = {
  checks_failed: ["Checks failing", "Fix pipeline", 0, "author", "code", true],
  changes_requested: ["Changes requested", "Address threads", 1, "author", "code", true],
  merge_conflict: ["Merge conflict", "Resolve conflicts", 2, "author", "code", true],
  ready_to_merge: ["Ready to merge", "Start session", 3, "author", "code", false],
  review_requested: ["Review requested", "Review", 4, "reviewer", "code", false],
  issue_assigned: ["Issue assigned", "Work on it", 5, "assigned", "code", false],
  notion_comment: ["Comment for you", "Draft a reply", 6, "reply", "mentions", false],
  gitlab_mention: ["Mention", "Answer", 6, "reply", "mentions", false],
  github_mention: ["Mention", "Answer", 6, "reply", "mentions", false],
  notion_task: ["Assigned to you", "Work on it", 7, "task", "tasks", false],
};
const SOURCES: Record<string, [string, string]> = {
  gitlab: ["GitLab", "gitlab"],
  github: ["GitHub", "github"],
  notion_tasks: ["Notion", "notion"],
  notion_docs: ["Notion", "notion"],
};

/** What the API adds to a stored item (see ``registry.present`` and the catalog): an item as the console gets it. */
export function presented(item: Omit<ItemOut, keyof Presentation> & Partial<Presentation>): ItemOut {
  const [label, session, urgency, work, tab, blocking] = KINDS[item.kind] ?? [item.kind, "Start session", 9, "assigned", "code", false];
  const [name, brand] = SOURCES[item.source] ?? [item.source, null];
  const ref = typeof item.payload.ref === "string" ? item.payload.ref : "";
  const code = item.source === "gitlab" || item.source === "github";
  const short = code ? (/([!#]\d+)$/.exec(ref)?.[1] ?? null) : typeof item.payload.task_id === "string" && work === "task" ? item.payload.task_id : null;
  const request = item.source === "gitlab" ? /!\d+$/.test(ref) : item.source === "github" && short !== null && item.kind !== "issue_assigned";
  return {
    source_name: name,
    brand,
    kind_label: label,
    session_label: session,
    urgency,
    work,
    tab,
    blocking,
    short_ref: short,
    group_key: request ? `${item.source}:${ref}` : null,
    review_clean: false,
    ...item,
  };
}

/** An MR whose checks failed, the item a session is started from. */
export const checksItem = (over: Partial<ItemOut> = {}): ItemOut => presented({
  id: 7,
  source: "gitlab",
  kind: "checks_failed",
  title: "Fix login",
  url: "https://gl/o/v2/-/merge_requests/3",
  project: "o/v2",
  state: "open",
  snooze_until: null,
  payload: { ref: "o/v2!3" },
  first_seen_at: "2026-11-17T10:00:00Z",
  updated_at: "2026-11-17T10:00:00Z",
  run: null,
  actions: [],
  unread: false,
  ...over,
});

export const PROMPTS: PromptOut[] = [
  {
    id: 11,
    name: "Fix failing checks",
    body: "Fix the checks of {{url}} ({{ title }}, {{ref}}) in {{project}}.",
    use_for: "checks_failed",
    used_by: [], included_by: [],
    version: 1,
    created_at: "",
    updated_at: "",
  },
  { id: 12, name: "Answer a comment", body: 'Answer on "{{page}}" {{unknown}}', use_for: "notion_comment", used_by: [], included_by: [], version: 1, created_at: "", updated_at: "" },
  { id: 13, name: "Plain", body: "Do {{title}} carefully", use_for: null, used_by: [], included_by: [], version: 1, created_at: "", updated_at: "" },
];
