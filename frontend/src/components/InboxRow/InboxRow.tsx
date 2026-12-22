"use client";

import CallSplit from "@mui/icons-material/CallSplit";
import ChatBubbleOutline from "@mui/icons-material/ChatBubbleOutlineOutlined";
import DragHandle from "@mui/icons-material/DragHandle";
import History from "@mui/icons-material/History";
import KeyboardArrowDown from "@mui/icons-material/KeyboardArrowDown";
import KeyboardDoubleArrowUp from "@mui/icons-material/KeyboardDoubleArrowUp";
import PriorityHigh from "@mui/icons-material/PriorityHigh";
import Remove from "@mui/icons-material/Remove";
import Sync from "@mui/icons-material/Sync";
import TaskAlt from "@mui/icons-material/TaskAlt";
import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Stack from "@mui/material/Stack";
import TableCell from "@mui/material/TableCell";
import TableRow from "@mui/material/TableRow";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useQuery } from "@tanstack/react-query";
import type { MouseEvent, ReactNode } from "react";

import { api, type ItemOut } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import {
  approversOf,
  branchProblems,
  dependsOnOf,
  draftOf,
  epicOf,
  filesOf,
  isBot,
  itemTime,
  pipelineUrl,
  priorityOf,
  priorityRank,
  shortRef,
  sourceBranchOf,
  sourceLabel,
  worktreeOf,
  type InboxTab,
} from "@/lib/items";

import { AvatarStack, InitialsAvatar } from "@/ui-kit";
import { BrandIcon } from "@/components/BrandIcon";
import { LocalPath } from "@/components/LocalPath";
import { PrimaryAction, RowMenu, StatusPicker, type RowHandlers } from "@/components/FastActions";

export const HIDE_MD = { display: { xs: "none", md: "table-cell" } };
/**
 * Columns after the title have fixed widths: all sections share one table, so widths taken from the content
 * would change whenever a section is collapsed or expanded.
 */
export const fixed = (px: number) => ({ width: px, minWidth: px, maxWidth: px });
/** Tighter side padding on the fixed columns: the room goes to the title, the one column that truncates. */
const COLUMN_PX = 1;
export const HIDE_SM = { display: { xs: "none", sm: "table-cell" } };

const stop = (e: MouseEvent) => e.stopPropagation();

export const CI: Record<string, { label: string; color: string; mark: string }> = {
  success: { label: "Passed", color: "success.main", mark: "✓" },
  failed: { label: "Failed", color: "error.main", mark: "✗" },
  running: { label: "Running", color: "info.main", mark: "●" },
  canceled: { label: "Canceled", color: "text.secondary", mark: "–" },
  skipped: { label: "Skipped", color: "text.secondary", mark: "–" },
  manual: { label: "Manual", color: "text.secondary", mark: "▸" },
};

export function ciOf(item: ItemOut) {
  return typeof item.payload.ci === "string" ? CI[item.payload.ci] : undefined;
}

export function threadsOf(item: ItemOut): number | null {
  return typeof item.payload.threads === "number" ? item.payload.threads : null;
}

export function pageOf(item: ItemOut): string | null {
  return typeof item.payload.page === "string" ? item.payload.page : null;
}

/** Comments show the comment itself; the page is shown next to it. */
export function displayTitle(item: ItemOut): string {
  const p = pageOf(item);
  return item.work === "reply" && p && item.title.startsWith(`${p}: `) ? item.title.slice(p.length + 2) : item.title;
}

export function authorOf(item: ItemOut): string | null {
  if (isBot(item)) return "Dependency bot";
  const author = typeof item.payload.author === "string" && item.payload.author ? item.payload.author : null;
  // Your own: your account's name, "You" until the next fetch brings it.
  if (item.work === "author") return author ?? "You";
  return author;
}

/** Pipeline status of a merge request as its mark alone (a sync icon while running), named on hover; a link to the pipeline when known; "-" without one. */
export function Pipeline({ item }: { item: ItemOut }) {
  const ci = ciOf(item);
  const url = pipelineUrl(item);
  if (!ci) return <Muted>-</Muted>;
  return (
    <Tooltip title={`CI ${ci.label.toLowerCase()}${url ? ", open the pipeline" : ""}`}>
      <Typography
        variant="body2"
        component={url ? "a" : "span"}
        href={url ?? undefined}
        target="_blank"
        rel="noopener noreferrer"
        onClick={stop}
        sx={{ color: ci.color, fontWeight: 500, textDecoration: "none", "&:hover": url ? { textDecoration: "underline" } : {} }}
      >
        {item.payload.ci === "running" ? <Sync sx={{ fontSize: 16, verticalAlign: "middle" }} /> : ci.mark}
      </Typography>
    </Tooltip>
  );
}

/** Unresolved review threads of a merge request; a check when every thread is resolved; "-" when there are none. */
export function Threads({ item }: { item: ItemOut }) {
  const threads = threadsOf(item);
  const total = typeof item.payload.threads_total === "number" ? item.payload.threads_total : 0;
  if (threads === 0 && total > 0) {
    const label = total === 1 ? "The thread is resolved" : `All ${total} threads resolved`;
    return (
      <Tooltip title={label}>
        <Box component="span" role="img" aria-label={label} sx={{ display: "inline-flex", color: "success.main" }}>
          <TaskAlt sx={{ fontSize: 16 }} />
        </Box>
      </Tooltip>
    );
  }
  if (!threads) return <Muted>-</Muted>;
  return (
    <Tooltip title={`${threads} unresolved thread${threads > 1 ? "s" : ""}`}>
      <Stack
        direction="row"
        spacing={0.4}
        sx={{ alignItems: "center", color: "warning.main" }}>
        <ChatBubbleOutline sx={{ fontSize: 15 }} />
        <Typography variant="body2" sx={{ fontWeight: 600 }}>
          {threads}
        </Typography>
      </Stack>
    </Tooltip>
  );
}

/**
 * Approval state of a merge or pull request; issues and missing data have no approval status.
 * Approved means someone approved and no required approval is left: then only who approved shows, as their circles.
 * Still waiting: how many approvals are left, and who approved so far. The host's flag alone is not enough: GitLab
 * without approval rules reports `approved: true` and `approvals_left: 0` on an MR nobody has approved.
 */
export function Approvals({ item }: { item: ItemOut }) {
  const p = item.payload;
  if (!item.group_key ||
      (p.approved !== true && typeof p.approvals_left !== "number")) return <Muted>-</Muted>;
  const left = typeof p.approvals_left === "number" ? p.approvals_left : 0;
  const names = approversOf(item);
  const done = names.length > 0 && left === 0;
  if (!done && left === 0) return <Tooltip title="No approvals yet"><span><Muted>None</Muted></span></Tooltip>;
  // Who approved: their circles say it, each named on hover.
  const people = names.length > 0 && <AvatarStack names={names} max={3} size={20} />;
  if (done) return people;
  return (
    <Stack direction="row" spacing={0.75} sx={{ alignItems: "center" }}>
      <Tooltip title={names.length ? "" : "No approvals yet"}>
        <Typography variant="body2" noWrap>{`${left} left`}</Typography>
      </Tooltip>
      {people}
    </Stack>
  );
}

/** Who opened the merge request, created the task or wrote the comment: their circle, like the approvers', named on hover; "-" when unknown. */
export function Author({ item }: { item: ItemOut }) {
  const creator = typeof item.payload.created_by === "string" && item.payload.created_by ? item.payload.created_by : null;
  const name = item.work === "task" ? creator : authorOf(item);
  return name ? <InitialsAvatar name={name} size={20} /> : <Muted>-</Muted>;
}

const BRANCH_ICON = {
  conflicts: { Icon: CallSplit, color: "error.main" },
  rebase: { Icon: History, color: "warning.main" },
} as const;

/** The MR source branch, an icon beside it for each problem (conflicts, behind its target), the detail on hover. */
export function BranchState({ item }: { item: ItemOut }) {
  const name = sourceBranchOf(item);
  const problems = branchProblems(item);
  if (!name && !problems.length) return <Muted>-</Muted>;
  return (
    <Stack
      direction="row"
      spacing={0.5}
      sx={{ alignItems: "center", minWidth: 0 }}>
      <Box sx={{ minWidth: 0, flexShrink: 1 }}>
        <Muted title={name ?? undefined}>{name ?? "-"}</Muted>
      </Box>
      {problems.map(({ kind, detail }) => {
        const { Icon, color } = BRANCH_ICON[kind];
        return (
          <Tooltip key={kind} title={detail}>
            <Box component="span" role="img" aria-label={detail} sx={{ display: "inline-flex", color, flexShrink: 0 }}>
              <Icon sx={{ fontSize: 16 }} />
            </Box>
          </Tooltip>
        );
      })}
    </Stack>
  );
}

/** The workspace checkout with the MR's branch on it, by folder name; the path on hover; "-" when none. */
export function Worktree({ item }: { item: ItemOut }) {
  const ws = useQuery({ queryKey: ["workspace"], queryFn: api.workspace });
  const repo = worktreeOf(item, ws.data?.repos ?? []);
  return (
    <Muted title={repo?.path}>
      <LocalPath path={repo?.path}>{repo?.name ?? "-"}</LocalPath>
    </Muted>
  );
}

/** The project of a merge request without its group ("frontend"); the full path on hover. */
function Project({ item }: { item: ItemOut }) {
  return <Muted title={item.project ?? undefined}>{item.project?.split("/").pop() ?? "-"}</Muted>;
}

/** Links to the linked items: the merge requests of a task, the task of a merge request. */
function Linked({ items }: { items: ItemOut[] }) {
  const label = (o: ItemOut) => shortRef(o) ?? o.title;
  // One link per merge request or task, even when it is open for several reasons.
  const unique = [...new Map(items.map((o) => [`${o.project ?? ""}${label(o)}`, o])).values()];
  if (!unique.length) return null;
  return (
    <>
      {unique.map((o) => (
        <span key={o.id}>
          {" · "}
          <Tooltip title={o.title}>
            <Link href={o.url ?? undefined} target="_blank" rel="noopener noreferrer" onClick={stop} underline="hover" color="inherit" sx={{ fontWeight: 600 }}>
              {label(o)}
            </Link>
          </Tooltip>
        </span>
      ))}
    </>
  );
}

/** By rank (urgent, high, medium, low); a priority Charles does not rank gets the last one. */
const PRIORITY_ICON = [
  { Icon: PriorityHigh, color: "error.main" },
  { Icon: KeyboardDoubleArrowUp, color: "error.main" },
  { Icon: DragHandle, color: "warning.main" },
  { Icon: KeyboardArrowDown, color: "text.secondary" },
];
const UNRANKED = { Icon: Remove, color: "text.secondary" };

/** A task's priority as an icon, named on hover; "-" without one. */
export function Priority({ item }: { item: ItemOut }) {
  const label = priorityOf(item);
  if (!label) return <Muted>-</Muted>;
  const { Icon, color } = PRIORITY_ICON[priorityRank(item)] ?? UNRANKED;
  return (
    <Tooltip title={`Priority: ${label}`}>
      <Box component="span" role="img" aria-label={`Priority: ${label}`} sx={{ display: "inline-flex", color }}>
        <Icon sx={{ fontSize: 18 }} />
      </Box>
    </Tooltip>
  );
}

/** A small grey label before a title ("Bot", "Draft"). */
function Tag({ children }: { children: ReactNode }) {
  return (
    <Box component="span" sx={{ mr: 0.75, px: 0.75, borderRadius: 1, fontSize: 11, fontWeight: 600, bgcolor: "action.selected", color: "text.secondary" }}>
      {children}
    </Box>
  );
}

function Muted({ children, title }: { children: ReactNode; title?: string }) {
  return (
    <Typography variant="body2" noWrap title={title} sx={{ color: "text.secondary" }}>
      {children}
    </Typography>
  );
}

const WHY: Record<string, string> = {
  mentioned: "Mentions you",
  addressed: "Addressed to you",
  replied: "Answer to you",
  your_task: "On your task",
};

/** Why a comment thread waits for you, from the strongest reason. */
export function whyLabel(item: ItemOut): string | null {
  return typeof item.payload.why === "string" ? (WHY[item.payload.why] ?? null) : null;
}

function snoozedUntil(item: ItemOut): string {
  return item.snooze_until
    ? new Date(item.snooze_until).toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" })
    : "-";
}

/** How many messages the comment's thread has: a bubble and the count, muted (a long thread is not a problem), the count spelled out on hover; "-" when unknown. */
export function ThreadLength({ item }: { item: ItemOut }) {
  const n = item.payload.comments;
  if (typeof n !== "number") return <Muted>-</Muted>;
  const label = `${n} message${n === 1 ? "" : "s"}`;
  return (
    <Tooltip title={label}>
      <Stack
        direction="row"
        spacing={0.4}
        role="img"
        aria-label={label}
        sx={{ alignItems: "center", color: "text.secondary" }}>
        <ChatBubbleOutline sx={{ fontSize: 15 }} />
        <Typography variant="body2">{n}</Typography>
      </Stack>
    </Tooltip>
  );
}

/** A column of a tab after the title: header, fixed width, the screens it shows on, and the cell. */
export interface InboxColumn {
  key: string;
  header: string;
  width: number;
  /** Icon-only columns are centered, so the icon sits under its header and apart from the next column. */
  align?: "center";
  hide?: { display: Record<string, string> };
  render: (item: ItemOut, ctx: { onStartSession: (item: ItemOut) => void }) => ReactNode;
}

/** The open tasks it waits for, each by its ID (its title on hover) and linked when it has a page; "-" for none. */
export function DependsOn({ item }: { item: ItemOut }) {
  const deps = dependsOnOf(item);
  if (deps.length === 0) return <Muted>-</Muted>;
  return (
    <Stack direction="row" spacing={0.75} useFlexGap onClick={(e) => e.stopPropagation()} sx={{ flexWrap: "wrap" }}>
      {deps.map((d, n) => {
        const label = d.task_id ?? d.title;
        return (
          <Tooltip key={`${label}-${n}`} title={d.title}>
            {d.url ? (
              <Link variant="body2" href={d.url} target="_blank" rel="noopener noreferrer" underline="hover" aria-label={d.title}>
                {label}
              </Link>
            ) : (
              <Typography variant="body2" noWrap aria-label={d.title}>
                {label}
              </Typography>
            )}
          </Tooltip>
        );
      })}
    </Stack>
  );
}

/**
 * The columns of each tab. Every tab reads the same way: the title (who and when below it), what the item is
 * about, its state, then one action. Only what helps decide what to do next is a column; the rest is in the
 * details panel.
 * - Tasks: how important (priority), which area (epic), how big (estimate), what it waits for (depends on), where
 *   it stands (status).
 * - Code: which project, where it is checked out here (worktree), branch (its name, an icon per problem: conflicts, behind its target), how big (changed files), its pipeline,
 *   open review threads, approvals. One row per merge request, whatever the number of open problems.
 * - Mentions (comments for you in Notion docs and tasks, GitLab MRs and issues): where, thread length, who wrote it, why you.
 */
export const TAB_COLUMNS: Record<InboxTab, InboxColumn[]> = {
  tasks: [
    { key: "priority", header: "Priority", width: 80, hide: HIDE_SM, render: (i) => <Priority item={i} /> },
    { key: "epic", header: "Epic", width: 150, hide: HIDE_MD, render: (i) => <Muted title={epicOf(i) ?? undefined}>{epicOf(i) ?? "-"}</Muted> },
    {
      key: "estimate",
      header: "Estimate",
      width: 80,
      hide: HIDE_MD,
      render: (i) => <Muted>{typeof i.payload.estimate_h === "number" ? `${i.payload.estimate_h} h` : "-"}</Muted>,
    },
    { key: "depends_on", header: "Depends on", width: 140, hide: HIDE_MD, render: (i) => <DependsOn item={i} /> },
    { key: "author", header: "Author", width: 72, hide: HIDE_SM, render: (i) => <Author item={i} /> },
    { key: "status", header: "Status", width: 160, render: (i) => <StatusPicker item={i} /> },
  ],
  code: [
    { key: "project", header: "Project", width: 130, hide: HIDE_MD, render: (i) => <Project item={i} /> },
    { key: "worktree", header: "Worktree", width: 140, hide: HIDE_MD, render: (i) => <Worktree item={i} /> },
    { key: "branch", header: "Branch", width: 180, hide: HIDE_MD, render: (i) => <BranchState item={i} /> },
    {
      key: "size",
      header: "Size",
      width: 80,
      hide: HIDE_MD,
      render: (i) => {
        const files = filesOf(i);
        return <Muted>{files === null ? "-" : `${files >= 1000 ? "1000+" : files} file${files === 1 ? "" : "s"}`}</Muted>;
      },
    },
    { key: "ci", header: "CI/CD", width: 64, align: "center", hide: HIDE_SM, render: (i) => <Pipeline item={i} /> },
    { key: "threads", header: "Threads", width: 80, hide: HIDE_SM, render: (i) => <Threads item={i} /> },
    { key: "author", header: "Author", width: 72, hide: HIDE_SM, render: (i) => <Author item={i} /> },
    { key: "approvals", header: "Approvals", width: 100, hide: HIDE_SM, render: (i) => <Approvals item={i} /> },
  ],
  mentions: [
    { key: "where", header: "Where", width: 220, hide: HIDE_MD, render: (i) => <Muted title={pageOf(i) ?? undefined}>{pageOf(i) ?? "-"}</Muted> },
    { key: "thread", header: "Thread", width: 80, hide: HIDE_MD, render: (i) => <ThreadLength item={i} /> },
    { key: "author", header: "Author", width: 72, hide: HIDE_SM, render: (i) => <Author item={i} /> },
    { key: "why", header: "Why you", width: 140, hide: HIDE_SM, render: (i) => <Muted>{whyLabel(i) ?? "-"}</Muted> },
  ],
};

/** Fixed widths shared by header and rows, so nothing moves when every section is collapsed and only the header is left. */
export const ACTION_WIDTH = 150;
export const CHECK_WIDTH = 48;
export const ICON_WIDTH = 28;
export const MENU_WIDTH = 48;
/** Cells before the tab's columns (checkbox, source, title) and after them (action, menu). */
export const FIXED_CELLS = 5;

/** The header row of a tab: the same cells as its rows. */
export function InboxHead({ tab }: { tab: InboxTab }) {
  const head = { py: 0.75, color: "text.secondary", fontSize: 12, fontWeight: 600, whiteSpace: "nowrap" as const };
  return (
    <TableRow>
      <TableCell padding="checkbox" sx={fixed(CHECK_WIDTH)} />
      <TableCell sx={{ ...fixed(ICON_WIDTH), px: 0 }} />
      {/* The title takes whatever the fixed columns leave. */}
      <TableCell sx={{ ...head, width: "100%" }}>{TAB_HEAD[tab]}</TableCell>
      {TAB_COLUMNS[tab].map((c) => (
        <TableCell key={c.key} align={c.align} sx={{ ...head, ...c.hide, ...fixed(c.width), px: COLUMN_PX }}>
          {c.header}
        </TableCell>
      ))}
      {/* No header over the action: the button says what it does. */}
      <TableCell sx={fixed(ACTION_WIDTH)} />
      <TableCell sx={{ ...fixed(MENU_WIDTH), pl: 0 }} />
    </TableRow>
  );
}

const TAB_HEAD: Record<InboxTab, string> = { tasks: "Task", code: "Merge request", mentions: "Comment" };

export interface RowProps extends RowHandlers {
  item: ItemOut;
  tab: InboxTab;
  active: boolean;
  checked: boolean;
  onOpen: (item: ItemOut) => void;
  onCheck: (item: ItemOut) => void;
  onUnsnooze: (item: ItemOut) => void;
  /** Items linked through a task ID (see ``linkedItems``). */
  linked?: ItemOut[];
  /** The other open items of the same merge request (see ``groupByMr``): their sessions are in the menu. */
  also?: ItemOut[];
  /** Proposals of this merge request waiting for your answer: the row's action opens them. */
  decisions?: number;
  /** Proposals of this merge request an agent is acting on (you answered): the row says so until they come back. */
  working?: number;
  /** Proposals of this merge request waiting on someone else (a merge, a release): nothing for you to decide. */
  waiting?: number;
}

/** One inbox row: the title with who and when below it, the tab's columns, the next step and the menu. */
export function InboxRow({ item, tab, active, checked, onOpen, onCheck, onUnsnooze, linked = [], also = [], decisions = 0, working = 0, waiting = 0, ...handlers }: RowProps) {
  const ref = shortRef(item);
  const { draft, title } = item.tab === "code" ? draftOf(item) : { draft: false, title: displayTitle(item) };
  const snoozed = item.state === "snoozed";
  const author = authorOf(item);
  return (
    <TableRow
      id={`item-${item.id}`}
      hover
      selected={active}
      aria-label={`Open ${title}`}
      onClick={() => onOpen(item)}
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.target !== e.currentTarget || (e.key !== "Enter" && e.key !== " ")) return;
        e.preventDefault();
        onOpen(item);
      }}
      sx={{ cursor: "pointer", "& td": { py: 0.5 }, "&:focus-visible": { outline: "2px solid", outlineColor: "primary.main", outlineOffset: -2 } }}
    >
      <TableCell padding="checkbox" onClick={stop} sx={fixed(CHECK_WIDTH)}>
        <Checkbox size="small" checked={checked} onChange={() => onCheck(item)} slotProps={{ input: { "aria-label": `Select ${title}` } }} />
      </TableCell>
      <TableCell sx={{ ...fixed(ICON_WIDTH), px: 0 }}>
        <Tooltip title={sourceLabel(item)}>
          <Box sx={{ display: "flex", color: "text.secondary" }}>
            <BrandIcon kind={item.brand} size={16} />
          </Box>
        </Tooltip>
      </TableCell>
      {/* The title takes whatever the fixed columns leave. */}
      <TableCell sx={{ maxWidth: 0, width: "100%" }}>
        {/* A flex line, so the unread dot is centered on the title's line; the text after it truncates on its own. */}
        <Typography
          variant="body2"
          component="div"
          title={title}
          sx={{ fontWeight: item.unread ? 700 : 400, display: "flex", alignItems: "center", minWidth: 0 }}>
          {item.unread && (
            <Box component="span" aria-label="Unread" sx={{ flexShrink: 0, width: 7, height: 7, borderRadius: "50%", bgcolor: "info.main", mr: 0.75 }} />
          )}
          <Box component="span" sx={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {ref && (
              <Box component="span" sx={{ color: "text.secondary", mr: 0.75, fontVariantNumeric: "tabular-nums", fontWeight: 400 }}>
                {ref}
              </Box>
            )}
            {isBot(item) && <Tag>Bot</Tag>}
            {draft && <Tag>Draft</Tag>}
            {title}
          </Box>
        </Typography>
        {/* Who, where the tab's Author column is hidden (small screens), and when (a snoozed item: when it comes back); a task also its sprint and merge requests. */}
        <Typography variant="caption" noWrap component="div" sx={{ color: "text.secondary" }}>
          {tab !== "code" && author && <Box component="span" sx={{ display: { xs: "inline", sm: "none" } }}>{`${author} · `}</Box>}
          <Tooltip title={snoozed ? "Back then" : new Date(itemTime(item)).toLocaleString()}>
            <span>{snoozed ? `Back ${snoozedUntil(item)}` : relativeTime(itemTime(item))}</span>
          </Tooltip>
          {item.payload.sprint_active === true && " · Current sprint"}
          {item.work === "task" && <Linked items={linked} />}
        </Typography>
      </TableCell>
      {TAB_COLUMNS[tab].map((c) => (
        <TableCell key={c.key} align={c.align} sx={{ ...c.hide, ...fixed(c.width), px: COLUMN_PX, whiteSpace: "nowrap", overflow: "hidden" }}>
          {c.render(item, { onStartSession: handlers.onStartSession })}
        </TableCell>
      ))}
      <TableCell align="right" sx={{ ...fixed(ACTION_WIDTH), whiteSpace: "nowrap" }}>
        {snoozed ? (
          <span onClick={stop}>
            <Button size="small" variant="outlined" onClick={() => onUnsnooze(item)}>
              Unsnooze
            </Button>
          </span>
        ) : decisions > 0 ? (
          <span onClick={stop}>
            {/* An agent left a choice to you: the panel shows the options and the chat. */}
            <Button size="small" variant="contained" color="warning" onClick={() => onOpen(item)} sx={{ whiteSpace: "nowrap", textTransform: "none" }}>
              {decisions > 1 ? `Decide (${decisions})` : "Decide"}
            </Button>
          </span>
        ) : working > 0 ? (
          <span onClick={stop}>
            {/* You answered: an agent acts on it. The panel shows the chat and its session. */}
            <Button size="small" variant="outlined" color="info" onClick={() => onOpen(item)} sx={{ whiteSpace: "nowrap", textTransform: "none" }}>
              In progress
            </Button>
          </span>
        ) : waiting > 0 ? (
          <span onClick={stop}>
            {/* The agent did its part: someone else must act (a merge, a release). The panel says who and what. */}
            <Button size="small" variant="outlined" color="inherit" onClick={() => onOpen(item)} sx={{ whiteSpace: "nowrap", textTransform: "none" }}>
              Waiting
            </Button>
          </span>
        ) : (
          <PrimaryAction item={item} onStartSession={handlers.onStartSession} />
        )}
      </TableCell>
      <TableCell sx={{ ...fixed(MENU_WIDTH), pl: 0 }}>
        <RowMenu item={item} also={also} {...handlers} />
      </TableCell>
    </TableRow>
  );
}
