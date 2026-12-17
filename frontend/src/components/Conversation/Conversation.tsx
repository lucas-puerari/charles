"use client";

import BuildOutlined from "@mui/icons-material/BuildOutlined";
import PersonOutline from "@mui/icons-material/PersonOutlineOutlined";
import SettingsOutlined from "@mui/icons-material/SettingsOutlined";
import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import SubdirectoryArrowRight from "@mui/icons-material/SubdirectoryArrowRight";
import KeyboardDoubleArrowDown from "@mui/icons-material/KeyboardDoubleArrowDown";
import PsychologyOutlined from "@mui/icons-material/PsychologyOutlined";
import TerminalOutlined from "@mui/icons-material/TerminalOutlined";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import { keyframes } from "@emotion/react";
import FormControlLabel from "@mui/material/FormControlLabel";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import type { Theme } from "@mui/material/styles";
import { useInfiniteQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";

import {
  CardSection,
  CopyButton,
  DiffStat,
  DiffView,
  FactList,
  MarkdownView,
  SearchField,
  SidePanel,
} from "@/ui-kit";
import { LocalPath } from "@/components/LocalPath";
import { api, type ConversationEntry, type ConversationPage, type SessionOut } from "@/lib/api";
import {
  formatCost,
  formatFull,
  modelName,
  relativeTime,
  sessionName,
  shortPath,
  spanSeconds,
} from "@/lib/format";
import { formatDuration } from "@/lib/insights";
import { diffStat } from "@/lib/diff";
import { matchesSearch } from "@/lib/query";
import { todosOf } from "@/lib/todos";
import { fileChangeOf, type FileChange } from "@/lib/toolCalls";
import { ContextGauge } from "@/components/ContextGauge";
import { SessionChanges } from "@/components/SessionChanges";
import { TaskChecklist } from "@/components/TaskChecklist";
import {
  EndSessionButton,
  ScreenPrompt,
  SessionComposer,
} from "@/components/SessionControls";

export const PAGE = 200;

const MONO = "ui-monospace, SFMono-Regular, Menlo, monospace";

export function TriggerChip({ trigger }: Pick<SessionOut, "trigger">) {
  return (
    <Chip
      size="small"
      variant="outlined"
      label={trigger === "automatic" ? "Automatic" : "Manual"}
      color={trigger === "automatic" ? "secondary" : "default"}
    />
  );
}

export function SourceChip({ source }: Pick<SessionOut, "source">) {
  return (
    <Chip
      size="small"
      variant="outlined"
      label={source === "internal" ? "Internal" : "charles run"}
      color={source === "internal" ? "primary" : "default"}
    />
  );
}

/** "Manual · charles run": who started a session, and from where (a run of Charles, or `charles run`). */
export function TriggerChips({
  session,
}: {
  session: Pick<SessionOut, "trigger" | "source">;
}) {
  return (
    <Stack direction="row" spacing={0.5}>
      <TriggerChip trigger={session.trigger} />
      <SourceChip source={session.source} />
    </Stack>
  );
}

function time(ts: string): string {
  return new Date(ts).toLocaleString(undefined, {
    dateStyle: "short",
    timeStyle: "medium",
  });
}

type Tone =
  "primary" | "success" | "secondary" | "warning" | "info" | "error" | "grey";

/** Who said it, how it looks: every kind of entry has its own label, icon and colour. */
const KIND: Record<
  ConversationEntry["kind"],
  { label: string; tone: Tone; icon: ReactNode }
> = {
  user: {
    label: "User",
    tone: "primary",
    icon: <PersonOutline sx={{ fontSize: 16 }} />,
  },
  assistant: {
    label: "Agent",
    tone: "success",
    icon: <SmartToyOutlined sx={{ fontSize: 16 }} />,
  },
  thinking: {
    label: "Thinking",
    tone: "secondary",
    icon: <PsychologyOutlined sx={{ fontSize: 16 }} />,
  },
  tool_call: {
    label: "Tool call",
    tone: "warning",
    icon: <BuildOutlined sx={{ fontSize: 16 }} />,
  },
  tool_result: {
    label: "Result",
    tone: "info",
    icon: <SubdirectoryArrowRight sx={{ fontSize: 16 }} />,
  },
  system: {
    label: "System",
    tone: "grey",
    icon: <SettingsOutlined sx={{ fontSize: 16 }} />,
  },
};

/** Tint and label colour of a tone, from the theme's colour channels (light and dark). */
function toneSx(tone: Tone) {
  if (tone === "grey")
    return { border: "divider", bg: "action.hover", text: "text.secondary" };
  return {
    border: `${tone}.main`,
    bg: (t: Theme) =>
      `rgba(${t.vars?.palette[tone].mainChannel ?? "0 0 0"} / 0.08)`,
    text: `${tone}.main`,
  };
}

/** Long text shows its start; the rest opens on request (prompts can be pages long). */
const CLIP_LINES = 14;
const CLIP_CHARS = 1400;

function Clipped({ text, children }: { text: string; children: ReactNode }) {
  const long = text.split("\n").length > CLIP_LINES || text.length > CLIP_CHARS;
  const [open, setOpen] = useState(false);
  if (!long) return <>{children}</>;
  return (
    <>
      <Box
        sx={
          open
            ? undefined
            : {
                maxHeight: 280,
                overflow: "hidden",
                maskImage: "linear-gradient(to bottom, black 70%, transparent)",
              }
        }
      >
        {children}
      </Box>
      <Button
        size="small"
        onClick={() => setOpen((o) => !o)}
        sx={{ mt: 0.5, px: 0.5, minWidth: 0 }}
      >
        {open ? "Show less" : `Show all (${text.split("\n").length} lines)`}
      </Button>
    </>
  );
}

/** Text up to the first line break. */
const firstLine = (text: string): string => text.split("\n", 1).join("");

/** The command or file a tool call is about, and the full input formatted for reading. */
export function toolSummary(entry: Pick<ConversationEntry, "tool" | "text">): {
  title: string;
  detail: string;
} {
  try {
    const input: unknown = JSON.parse(entry.text);
    if (input && typeof input === "object" && !Array.isArray(input)) {
      const fields = input as Record<string, unknown>;
      const pick = [
        "description",
        "command",
        "cmd",
        "file_path",
        "path",
        "pattern",
        "url",
        "query",
        "prompt",
      ]
        .map((k) => fields[k])
        .find((v): v is string => typeof v === "string" && v.trim() !== "");
      const title =
        pick ??
        Object.values(fields).find((v): v is string => typeof v === "string") ??
        "";
      // The command a shell call runs (codex's exec_command calls it cmd).
      const command = [fields.command, fields.cmd].find((v): v is string => typeof v === "string");
      const detail = command ?? JSON.stringify(input, null, 2);
      return { title: firstLine(title), detail };
    }
  } catch {
    // Not JSON: show it as it is.
  }
  return { title: firstLine(entry.text), detail: entry.text };
}

function Pre({ text }: { text: string }) {
  return (
    <Box
      component="pre"
      sx={{
        m: 0,
        whiteSpace: "pre-wrap",
        overflowWrap: "anywhere",
        fontFamily: MONO,
        fontSize: 12,
        maxHeight: 360,
        overflow: "auto",
      }}
    >
      {text}
    </Box>
  );
}

const entryChrome = {
  border: 1,
  borderColor: "divider",
  borderRadius: 1.5,
  overflow: "hidden",
} as const;

function EntryFrame({ header, children, bgcolor }: { header: ReactNode; children: ReactNode; bgcolor: string | ((t: Theme) => string) }) {
  return (
    <Box sx={{ ...entryChrome, bgcolor }}>
      <Box sx={{ px: 1.5, pt: 0.75 }}>{header}</Box>
      <Box sx={{ px: 1.5, pt: 0.5, pb: 1.25 }}>{children}</Box>
    </Box>
  );
}

const sweep = keyframes`
  from { transform: translateX(-100%); }
  to { transform: translateX(100%); }
`;

/** Soft bars inside the same frame and spacing as a real conversation entry. */
function EntryPlaceholder({ lines }: { lines: number[] }) {
  const bar = (width: number, height = 10) => (
    <Box sx={{ width: `${width}%`, height, borderRadius: 0.5, bgcolor: "divider", overflow: "hidden", position: "relative",
      "&::after": {
        content: '""', position: "absolute", inset: 0,
        background: (t: Theme) => `linear-gradient(90deg, transparent, ${t.vars?.palette.action.hover}, transparent)`,
        animation: `${sweep} 1.6s ease-in-out infinite`,
        "@media (prefers-reduced-motion: reduce)": { animation: "none" },
      },
    }} />
  );
  return (
    <Box data-testid="entry-placeholder" aria-hidden="true">
      <EntryFrame bgcolor="background.paper" header={
        <Stack
          direction="row"
          sx={{ alignItems: "center", minHeight: 20 }}>
          {bar(10)}
          <Box sx={{ ml: "auto", width: "14%" }}>{bar(100, 9)}</Box>
        </Stack>
      }>
        <Stack spacing={0.75} sx={{ py: 0.5 }}>
          {lines.map((width, i) => <Box key={i}>{bar(width)}</Box>)}
        </Stack>
      </EntryFrame>
    </Box>
  );
}

/** A tinted box with a header (icon, who, extra, time): every entry looks like one, coloured by who said it. */
function EntryBox({
  entry,
  label,
  extra,
  collapsible,
  children,
}: {
  entry: ConversationEntry;
  label?: string;
  extra?: ReactNode;
  collapsible?: boolean;
  children: ReactNode;
}) {
  // The server may send a kind this console does not know yet.
  const kind = Object.hasOwn(KIND, entry.kind) ? KIND[entry.kind] : KIND.system;
  const tone = toneSx(entry.is_error ? "error" : kind.tone);
  const header = (
    <Stack
      direction="row"
      spacing={0.75}
      sx={{ alignItems: "center", minWidth: 0, color: tone.text }}>
      {kind.icon}
      <Typography
        variant="caption"
        sx={{ fontWeight: 700, flexShrink: 0 }}>
        {label ?? kind.label}
      </Typography>
      {extra && (
        <Typography
          variant="caption"
          noWrap
          sx={{ color: "text.secondary", minWidth: 0, flex: 1, fontFamily: MONO }}>
          {extra}
        </Typography>
      )}
      {entry.ts && (
        <Typography
          variant="caption"
          sx={{ color: "text.secondary", ml: "auto !important", flexShrink: 0 }}>
          {time(entry.ts)}
        </Typography>
      )}
    </Stack>
  );
  const box = { ...entryChrome, bgcolor: tone.bg };
  const cut = entry.truncated && (
    <Typography
      variant="caption"
      sx={{ color: "text.secondary", display: "block", mt: 0.5 }}>
      Truncated: the rest is in the transcript.
    </Typography>
  );
  if (collapsible) {
    return (
      <Box
        component="details"
        sx={{
          ...box,
          "& > summary": {
            cursor: "pointer",
            listStyle: "none",
            px: 1.5,
            py: 0.75,
          },
          "& > summary::-webkit-details-marker": { display: "none" },
        }}
      >
        <summary>{header}</summary>
        <Box sx={{ px: 1.5, pb: 1.25 }}>
          {children}
          {cut}
        </Box>
      </Box>
    );
  }
  return <EntryFrame header={header} bgcolor={tone.bg}>{children}{cut}</EntryFrame>;
}

const tagText = (text: string, tag: string): string | null =>
  new RegExp(`<${tag}>([\\s\\S]*?)</${tag}>`).exec(text)?.[1]?.trim() ?? null;

/**
 * A slash command the CLI recorded as markup (`<command-name>/clear</command-name><command-args>…`), as
 * "/clear …"; ``null`` for any other message.
 */
export function slashCommand(text: string): string | null {
  const name = tagText(text, "command-name");
  if (!name) return null;
  const args = tagText(text, "command-args");
  const command = name.startsWith("/") ? name : `/${name}`;
  return args ? `${command} ${args}` : command;
}

/** A background task the CLI reports done, as it writes it into the conversation (``<task-notification>``). */
export interface TaskNotification {
  taskId: string | null;
  status: string | null;
  summary: string | null;
  outputFile: string | null;
}

/** What the CLI wraps around what it writes into a user message: blocks a person did not type as such. */
const BLOCK =
  /<(task-notification|pasted_content|system-reminder|bash-input|bash-stdout|bash-stderr|local-command-stdout|local-command-stderr|local-command-caveat)(?:\s[^>]*)?>([\s\S]*?)<\/\1(?:\s[^>]*)?>/g;
/** How Claude Code opens the summary it writes when a conversation runs out of context. */
const SUMMARY_START = "This session is being continued from a previous conversation";

/** A part of a user message, as the CLI wrote it. */
export type Segment =
  | { kind: "text"; text: string }
  | { kind: "summary"; text: string }
  | { kind: "task"; notification: TaskNotification }
  | { kind: "pasted"; text: string; segments: Segment[] }
  | { kind: "reminder"; text: string }
  | { kind: "shell"; text: string }
  | { kind: "output"; text: string; error: boolean };

function textSegment(text: string): Segment[] {
  const trimmed = text.trim();
  if (!trimmed) return [];
  return [{ kind: trimmed.startsWith(SUMMARY_START) ? "summary" : "text", text: trimmed }];
}

/**
 * A user message split into what you typed and what the CLI wrapped in markup: a background task's end, a paste
 * (its own parts inside), a system reminder, a shell command run with ``!`` and its output, a local command's
 * output, and the summary of an earlier conversation. Empty outputs and the CLI's caveats are left out.
 */
export function messageSegments(text: string): Segment[] {
  const out: Segment[] = [];
  let last = 0;
  for (const match of text.matchAll(BLOCK)) {
    const [whole, tag = "", body = ""] = match;
    out.push(...textSegment(text.slice(last, match.index)));
    last = match.index + whole.length;
    const inner = body.trim();
    if (tag === "task-notification") {
      out.push({
        kind: "task",
        notification: {
          taskId: tagText(body, "task-id"),
          status: tagText(body, "status"),
          summary: tagText(body, "summary"),
          outputFile: tagText(body, "output-file"),
        },
      });
    } else if (tag === "pasted_content") {
      out.push({ kind: "pasted", text: inner, segments: messageSegments(inner) });
    } else if (tag === "system-reminder") {
      out.push({ kind: "reminder", text: inner });
    } else if (tag === "bash-input") {
      out.push({ kind: "shell", text: inner });
    } else if (tag !== "local-command-caveat" && inner) {
      out.push({ kind: "output", text: inner, error: tag.endsWith("stderr") });
    }
  }
  out.push(...textSegment(text.slice(last)));
  return out;
}

const SEGMENT_LABEL: Record<Segment["kind"], string> = {
  text: "You",
  summary: "Earlier conversation, summarized",
  task: "Background task",
  pasted: "You",
  reminder: "System reminder",
  shell: "Shell command",
  output: "Command output",
};

/** The label of a message: "You" when you wrote any of it, else what the CLI put there. */
export function segmentsLabel(segments: Segment[]): string | undefined {
  if (segments.some((p) => p.kind === "text" || p.kind === "pasted")) return undefined;
  return segments[0] ? SEGMENT_LABEL[segments[0].kind] : undefined;
}

/** Folded until opened: what is there to read only when you want to. */
function Folded({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Box component="details" sx={{ "& > summary": { cursor: "pointer", color: "text.secondary", fontSize: 12 } }}>
      <summary>{title}</summary>
      <Box sx={{ mt: 0.75 }}>{children}</Box>
    </Box>
  );
}

/** The parts of a user message, each as what it is. */
function SegmentsView({ segments }: { segments: Segment[] }) {
  return (
    <Stack spacing={1}>
      {segments.map((part, i) => {
        switch (part.kind) {
          case "text":
            return (
              <Clipped key={i} text={part.text}>
                <MarkdownView source={part.text} />
              </Clipped>
            );
          case "summary":
            return (
              <Folded key={i} title="Summary of the earlier conversation">
                <MarkdownView source={part.text} />
              </Folded>
            );
          case "task":
            return <NotificationView key={i} notification={part.notification} />;
          case "pasted":
            return (
              <Box key={i} aria-label="Pasted text" sx={{ borderLeft: 2, borderColor: "divider", pl: 1.25 }}>
                <Typography
                  variant="caption"
                  component="div"
                  sx={{ color: "text.secondary", mb: 0.5 }}>
                  Pasted
                </Typography>
                <Clipped text={part.text}>
                  <SegmentsView segments={part.segments} />
                </Clipped>
              </Box>
            );
          case "reminder":
            return (
              <Folded key={i} title="System reminder">
                <Pre text={part.text} />
              </Folded>
            );
          case "shell":
            return <Pre key={i} text={`$ ${part.text}`} />;
          case "output":
            return (
              <Box key={i} sx={part.error ? { color: "error.main" } : undefined}>
                <Pre text={part.text} />
              </Box>
            );
        }
      })}
    </Stack>
  );
}

const TASK_SEVERITY: Record<string, "success" | "error" | "warning"> = { completed: "success", failed: "error", killed: "warning" };

/** A background task's end: its status, what it did, and where its output went. */
function NotificationView({ notification: n }: { notification: TaskNotification }) {
  return (
    <Alert severity={TASK_SEVERITY[n.status ?? ""] ?? "info"} variant="outlined" sx={{ py: 0, "& .MuiAlert-message": { minWidth: 0 } }}>
      <Typography variant="body2">{n.summary ?? `Background task ${n.status ?? "ended"}`}</Typography>
      {n.outputFile && (
        <Typography
          variant="caption"
          component="div"
          sx={{ color: "text.secondary", fontFamily: MONO, overflowWrap: "anywhere" }}>
          {n.outputFile}
        </Typography>
      )}
    </Alert>
  );
}

/** A call that edits or writes a file: the file in the header, and what changes in it as a diff. */
function FileChangeView({ entry, change }: { entry: ConversationEntry; change: FileChange }) {
  const lines = change.kind === "write" ? change.content.split("\n").length : 0;
  const extra = (
    <>
      {change.path ?? "Patch"}
      {" · "}
      {change.kind === "write" ? `${lines} ${lines === 1 ? "line" : "lines"}` : <DiffStat {...diffStat(change.lines)} />}
    </>
  );
  return (
    <EntryBox entry={entry} label={String(entry.tool)} extra={extra} collapsible>
      {change.kind === "write" ? <Pre text={change.content} /> : <DiffView lines={change.lines} />}
    </EntryBox>
  );
}

/** One entry of the conversation, boxed and coloured by who said it. */
export function EntryView({ entry }: { entry: ConversationEntry }) {
  switch (entry.kind) {
    case "user": {
      const command = slashCommand(entry.text);
      const segments = command ? [] : messageSegments(entry.text);
      if (!command && !(segments.length === 1 && segments[0]?.kind === "text")) {
        return (
          <EntryBox entry={entry} label={segmentsLabel(segments)}>
            <SegmentsView segments={segments} />
          </EntryBox>
        );
      }
      if (command) {
        return (
          <EntryBox entry={entry}>
            <Chip size="small" variant="outlined" label={command} sx={{ maxWidth: "100%" }} />
          </EntryBox>
        );
      }
      return (
        <EntryBox entry={entry}>
          <Clipped text={entry.text}>
            <MarkdownView source={entry.text} />
          </Clipped>
        </EntryBox>
      );
    }
    case "assistant":
      return (
        <EntryBox entry={entry}>
          <Clipped text={entry.text}>
            <MarkdownView source={entry.text} />
          </Clipped>
        </EntryBox>
      );
    case "thinking":
      return (
        <EntryBox entry={entry} collapsible>
          <Box sx={{ color: "text.secondary", fontStyle: "italic" }}>
            <MarkdownView source={entry.text} />
          </Box>
        </EntryBox>
      );
    case "tool_call": {
      const change = fileChangeOf(entry);
      if (change) return <FileChangeView entry={entry} change={change} />;
      const { title, detail } = toolSummary(entry);
      return (
        <EntryBox
          entry={entry}
          label={entry.tool ?? "Tool"}
          extra={title}
          collapsible
        >
          <Pre text={detail} />
        </EntryBox>
      );
    }
    case "tool_result":
      return (
        <EntryBox
          entry={entry}
          label={`${entry.is_error ? "Error from" : "Result of"} ${entry.tool ?? "tool"}`}
          extra={entry.text.split("\n")[0]}
          collapsible
        >
          <Pre text={entry.text} />
        </EntryBox>
      );
    default:
      return (
        <EntryBox entry={entry} collapsible>
          <Pre text={entry.text} />
        </EntryBox>
      );
  }
}

/**
 * Tool calls of the current turn still without a result: what a waiting session is stopped on.
 * Results carry no call id, so each one settles the oldest open call of the same tool.
 */
export function pendingCalls(entries: ConversationEntry[]): ConversationEntry[] {
  const open: ConversationEntry[] = [];
  const turnStart = entries.findLastIndex((e) => e.kind === "user") + 1;
  for (const e of entries.slice(turnStart)) {
    if (e.kind === "tool_call") open.push(e);
    if (e.kind === "tool_result") {
      const at = open.findIndex((c) => c.tool === e.tool);
      if (at >= 0) open.splice(at, 1);
    }
  }
  return open;
}

interface PendingQuestion { header: string | null; question: string; multi: boolean; options: { label: string; description: string | null }[] }

/** The questions of a question tool (Claude's AskUserQuestion, OpenCode's question), or null for any other call. */
export function questionsOf(entry: Pick<ConversationEntry, "text">): PendingQuestion[] | null {
  let input: unknown;
  try {
    input = JSON.parse(entry.text);
  } catch {
    return null;
  }
  const list = (input as { questions?: unknown } | null)?.questions;
  if (!Array.isArray(list) || list.length === 0) return null;
  const str = (v: unknown) => (typeof v === "string" && v.trim() ? v : null);
  return list.flatMap((q): PendingQuestion[] => {
    if (!q || typeof q !== "object") return [];
    const f = q as Record<string, unknown>;
    const question = str(f.question);
    if (!question) return [];
    const options = (Array.isArray(f.options) ? f.options : []).flatMap((o) => {
      const label = typeof o === "string" ? str(o) : str((o as Record<string, unknown> | null)?.label);
      return label ? [{ label, description: typeof o === "object" ? str((o as Record<string, unknown>).description) : null }] : [];
    });
    return [{ header: str(f.header), question, multi: f.multiSelect === true || f.multiple === true, options }];
  });
}

/** What a waiting session asks: its questions with their options, or the tool it wants permission for. */
function PendingCallCard({ calls, resumeCommand }: { calls: ConversationEntry[]; resumeCommand: string | null }) {
  const asked = calls.map((c) => ({ call: c, questions: questionsOf(c) }));
  const tone = toneSx("warning");
  return (
    <Box role="region" aria-label="Waiting for your answer" sx={{ ...entryChrome, borderColor: tone.border, bgcolor: tone.bg }}>
      <Stack spacing={1.5} sx={{ px: 1.5, py: 1.25 }}>
        <Typography
          variant="caption"
          sx={{ fontWeight: 700, color: tone.text }}>
          Waiting for your answer
        </Typography>
        {asked.map(({ call, questions }, i) =>
          questions ? (
            questions.map((q, j) => (
              <Box key={`${i}-${j}`}>
                {q.header && <Chip size="small" variant="outlined" label={q.header} sx={{ mb: 0.5 }} />}
                <Typography variant="body2" sx={{ fontWeight: 700 }}>
                  {q.question}
                </Typography>
                {q.multi && (
                  <Typography variant="caption" sx={{ color: "text.secondary" }}>
                    You can pick more than one.
                  </Typography>
                )}
                <Box component="ol" sx={{ m: 0, mt: 0.5, pl: 3 }}>
                  {q.options.map((o) => (
                    <Box component="li" key={o.label} sx={{ mb: 0.25 }}>
                      <Typography variant="body2" component="span" sx={{ fontWeight: 600 }}>
                        {o.label}
                      </Typography>
                      {o.description && (
                        <Typography variant="body2" component="span" sx={{ color: "text.secondary" }}>
                          {`: ${o.description}`}
                        </Typography>
                      )}
                    </Box>
                  ))}
                </Box>
              </Box>
            ))
          ) : (
            <Box key={i}>
              <Typography variant="body2" sx={{ fontWeight: 700 }}>
                Permission requested: {call.tool ?? "a tool"}
              </Typography>
              <Pre text={toolSummary(call).detail} />
            </Box>
          ),
        )}
        <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
          <Typography
            variant="caption"
            sx={{ color: "text.secondary", flex: 1 }}>
            Answer in the terminal where the session runs{resumeCommand ? ", or resume it there" : ""}.
          </Typography>
          {resumeCommand && <CopyButton text={resumeCommand} label="Copy resume command" />}
        </Stack>
      </Stack>
    </Box>
  );
}

/** Entries shown with the current switches and search. */
export function visibleEntries(
  entries: ConversationEntry[],
  opts: { thinking: boolean; tools: boolean; search: string },
) {
  return entries.filter(
    (e) =>
      (opts.thinking || e.kind !== "thinking") &&
      (opts.tools || (e.kind !== "tool_call" && e.kind !== "tool_result")) &&
      (!opts.search.trim() ||
        matchesSearch(`${e.tool ?? ""} ${e.text}`, opts.search)),
  );
}

const ACTIVITY = {
  online: { label: "Online", color: "success" },
  offline: { label: "Offline", color: "default" },
} as const;

const when = (iso: string | null) =>
  iso ? `${relativeTime(iso)} · ${new Date(iso).toLocaleString()}` : "-";

/** Everything Charles knows about the session: where, when, usage and how to resume it. */
function SessionFacts({ session }: { session: SessionOut }) {
  return (
    <>
      <CardSection title="Session">
        <FactList
          facts={[
            { label: "Project", value: <LocalPath path={session.project_dir}>{session.project_dir ?? "-"}</LocalPath> },
            { label: "CLI", value: session.cli },
            { label: "Model", value: modelName(session.model) },
            { label: "Status", value: session.status },
            { label: "Started", value: when(session.started_at) },
            { label: "Last activity", value: when(session.last_event_at) },
            { label: "Duration", value: formatDuration(spanSeconds(session.started_at, session.last_event_at)) },
            {
              label: "CLI session id",
              value: (
                <Stack direction="row" spacing={0.5} sx={{ alignItems: "center" }}>
                  <Box component="code" sx={{ fontFamily: MONO, fontSize: 12 }}>
                    {session.external_id}
                  </Box>
                  <CopyButton
                    text={session.external_id}
                    label="Copy session id"
                  />
                </Stack>
              ),
            },
          ]}
        />
      </CardSection>
      <CardSection title="Usage">
        <FactList
          facts={[
            { label: "Turns", value: formatFull(session.turns) },
            { label: "Requests", value: formatFull(session.requests) },
            { label: "Tokens in", value: formatFull(session.tokens_in) },
            { label: "Tokens out", value: formatFull(session.tokens_out) },
            { label: "Cache read", value: formatFull(session.cache_read) },
            { label: "Cache write", value: formatFull(session.cache_write) },
            {
              label: "Context",
              value: session.context_window
                ? `${formatFull(session.context_tokens)} of ${formatFull(session.context_window)}`
                : formatFull(session.context_tokens),
            },
            { label: "Cost", value: formatCost(session.cost) },
          ]}
        />
      </CardSection>
      {session.resume_command && (
        <CardSection title="Resume">
          <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
            <Box
              component="code"
              sx={{
                flex: 1,
                minWidth: 0,
                fontFamily: MONO,
                fontSize: 12,
                p: 1,
                bgcolor: "action.hover",
                borderRadius: 1,
                overflowWrap: "anywhere",
              }}
            >
              {session.resume_command}
            </Box>
            <CopyButton
              text={session.resume_command}
              label="Copy resume command"
            />
          </Stack>
        </CardSection>
      )}
    </>
  );
}

/**
 * A session in the side panel: its history as a conversation (prompts, answers in markdown, thinking and
 * tool calls collapsed), read on demand from the CLI's transcript page by page and never stored, and its details.
 */
export function ConversationDrawer({
  session,
  onClose,
}: {
  session: SessionOut;
  onClose: () => void;
}) {
  const [tab, setTab] = useState("conversation");
  const body = useRef<HTMLDivElement>(null);
  const sentinel = useRef<HTMLDivElement>(null);
  const queryClient = useQueryClient();
  const [visible, setVisible] = useState(false);
  const [closing, setClosing] = useState(false);
  const [newCount, setNewCount] = useState(0);
  const follow = useRef(false);
  const [thinking, setThinking] = useState(false);
  // Only prompts and answers by default: tool calls and thinking are a switch away.
  const [tools, setTools] = useState(false);
  const [search, setSearch] = useState("");
  const queryKey = useMemo(() => ["conversation", session.id] as const, [session.id]);
  const pages = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam }) => api.conversation(session.id, pageParam, PAGE),
    initialPageParam: 0,
    getNextPageParam: (last, all) => {
      const loaded = all.reduce((n, p) => n + p.items.length, 0);
      return last.available && loaded < last.total && last.items.length > 0
        ? loaded
        : undefined;
    },
    // The transcript path may not have been discovered yet when the panel first opens.
    refetchInterval: (query) => query.state.data?.pages[0]?.available === false && !closing ? 5000 : false,
  });
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = pages;
  const entries = useMemo(
    () => pages.data?.pages.flatMap((p) => p.items) ?? [],
    [pages.data],
  );
  const first = pages.data?.pages[0];
  const shown = visibleEntries(entries, { thinking, tools, search });
  // Only once the whole history is loaded: an older page's last call may have its result on the next one.
  const pending = session.status === "waiting" && first?.available && !hasNextPage ? pendingCalls(entries) : [];
  // From every entry, shown or not (tools are hidden by default), once the whole history is loaded.
  const todos = useMemo(() => (first?.available && !hasNextPage ? todosOf(entries) : null), [first?.available, hasNextPage, entries]);
  const activity = ACTIVITY[session.activity];
  const talking = tab === "conversation";
  const loaded = entries.length;

  const scrollToBottom = () => {
    body.current?.scrollTo({ top: body.current.scrollHeight, behavior: "smooth" });
    setNewCount(0);
  };

  // Whether the log is scrolled away from its end: only then the scroll-down button shows.
  const [away, setAway] = useState(false);
  useEffect(() => {
    const el = body.current;
    if (!talking || !el) return;
    const update = () => setAway(el.scrollHeight - el.scrollTop - el.clientHeight > 80);
    update();
    el.addEventListener("scroll", update, { passive: true });
    return () => el.removeEventListener("scroll", update);
  }, [talking, loaded]);

  useLayoutEffect(() => {
    if (follow.current) {
      follow.current = false;
      body.current?.scrollTo({ top: body.current.scrollHeight });
    }
  }, [loaded]);

  useEffect(() => {
    if (!talking || closing || !first?.available || !body.current || !sentinel.current ||
        typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver((entries) => setVisible(entries.some((e) => e.isIntersecting)), {
      root: body.current,
      rootMargin: "200px",
    });
    observer.observe(sentinel.current);
    return () => {
      observer.disconnect();
      setVisible(false);
    };
  }, [talking, closing, first?.available, session.id]);

  useEffect(() => {
    if (!talking || closing || !first?.available || !hasNextPage || isFetchingNextPage ||
        (typeof IntersectionObserver !== "undefined" && !visible)) return;
    void fetchNextPage();
  }, [visible, talking, closing, first?.available, hasNextPage, isFetchingNextPage, fetchNextPage]);

  useEffect(() => {
    if (!talking || closing || !first?.available) return;
    if (hasNextPage) return; // The sentinel loads the rest of the history first.
    const stop = new AbortController();
    // A function, not a flag: TypeScript would keep a checked flag narrowed across the await below.
    const stopped = () => stop.signal.aborted;
    let inFlight = false;
    const checkTail = async () => {
      if (inFlight || stopped()) return;
      const current = queryClient.getQueryData<InfiniteData<ConversationPage, number>>(queryKey);
      const previous = current?.pages.at(-1);
      if (!current || !previous?.available) return;
      inFlight = true;
      const loaded = current.pages.reduce((n, p) => n + p.items.length, 0);
      // OpenCode updates tool parts in place (running -> completed) without adding rows.
      // Re-read its last page rather than only requesting rows after the current tail.
      // Each page starts where the ones before it end, so the last one starts at what precedes it.
      const offset = session.cli === "opencode" ? loaded - previous.items.length : loaded;
      try {
        const tail = await api.conversation(session.id, offset, PAGE);
        if (stopped() || !tail.available) return;
        const changed = session.cli === "opencode"
          ? previous.total !== tail.total || JSON.stringify(previous.items) !== JSON.stringify(tail.items)
          : tail.items.length > 0;
        if (!changed) return;
        const el = body.current;
        const pinned = !!el && el.scrollHeight - el.scrollTop - el.clientHeight <= 48;
        const delta = session.cli === "opencode" ? Math.max(0, tail.items.length - previous.items.length) : tail.items.length;
        follow.current = pinned && delta > 0;
        if (!pinned && delta) setNewCount((n) => n + delta);
        queryClient.setQueryData<InfiniteData<ConversationPage, number>>(queryKey, (old) => {
          if (!old) return old;
          return session.cli === "opencode"
            ? { ...old, pages: [...old.pages.slice(0, -1), tail] }
            : { pages: [...old.pages, tail], pageParams: [...old.pageParams, offset] };
        });
      } catch {
        // The next poll can retry a transient read failure.
      } finally {
        inFlight = false;
      }
    };
    // Activity in the session list can be stale; keep checking while the conversation is open,
    // even when scrolled away from the end or the CLI has just gone offline.
    const timer = setInterval(() => void checkTail(), 5000);
    return () => {
      stop.abort();
      clearInterval(timer);
    };
  }, [talking, closing, first?.available, hasNextPage, queryClient, queryKey, session.id, session.cli]);

  return (
    <SidePanel
      label="Session"
      closeLabel="Close conversation"
      onClose={onClose}
      onClosing={() => setClosing(true)}
      icon={<TerminalOutlined fontSize="small" />}
      overline={
        <>
          {session.cli} · {modelName(session.model)} ·{" "}
          <LocalPath path={session.project_dir}>{shortPath(session.project_dir)}</LocalPath>
        </>
      }
      title={sessionName(session).text}
      chips={
        <>
          <Chip
            size="small"
            label={activity.label}
            color={activity.color}
            variant={session.activity === "online" ? "filled" : "outlined"}
          />
          <TriggerChips session={session} />
          <Chip
            size="small"
            variant="outlined"
            label={[
              `${formatFull(session.turns)} ${session.turns === 1 ? "turn" : "turns"}`,
              session.cost > 0 ? formatCost(session.cost) : null,
            ]
              .filter(Boolean)
              .join(" · ")}
          />
          <ContextGauge session={session} />
          <Typography
            variant="caption"
            sx={{ color: "text.secondary", alignSelf: "center" }}>
            {relativeTime(session.last_event_at)}
          </Typography>
        </>
      }
      headerActions={(close) => (
        <>
          <EndSessionButton session={session} onEnded={close} />
          {session.resume_command && (
            <CopyButton
              text={session.resume_command}
              label="Copy resume command"
            />
          )}
        </>
      )}
      tabs={[
        { value: "conversation", label: "Conversation" },
        ...(session.project_dir ? [{ value: "changes", label: "Changes" }] : []),
        { value: "details", label: "Details" },
      ]}
      tab={tab}
      onTab={setTab}
      toolbar={
        talking && (
          <>
            <Box sx={{ flex: "0 1 340px", minWidth: 220 }}>
              <SearchField
                value={search}
                onChange={setSearch}
                placeholder="Search the conversation"
                label="Search the conversation"
                fullWidth
              />
            </Box>
            {first?.available && (
              <Typography variant="caption" sx={{ color: "text.secondary" }}>
                {shown.length === entries.length
                  ? `${entries.length}`
                  : `${shown.length} of ${entries.length}`}
                {entries.length < first.total ? ` (${first.total} in all)` : ""}{" "}
                entries
              </Typography>
            )}
            <Stack direction="row" spacing={0.5} sx={{ ml: "auto" }}>
              <FormControlLabel
                control={
                  <Switch
                    size="small"
                    checked={tools}
                    onChange={(e) => setTools(e.target.checked)}
                  />
                }
                label="Tools"
                slotProps={{ typography: { variant: "body2" } }}
              />
              <FormControlLabel
                control={
                  <Switch
                    size="small"
                    checked={thinking}
                    onChange={(e) => setThinking(e.target.checked)}
                  />
                }
                label="Thinking"
                slotProps={{ typography: { variant: "body2" } }}
              />
            </Stack>
          </>
        )
      }
      footer={
        talking && (session.controllable || !!todos?.length) && (
          <Stack spacing={1}>
            {todos && <TaskChecklist todos={todos} />}
            {session.controllable && <SessionComposer session={session} />}
          </Stack>
        )
      }
      bodyRef={body}
      bodyRole={talking ? "log" : undefined}
      bodyLabel={talking ? "Conversation" : undefined}
    >
      {talking ? (
        <>
        <Stack spacing={1.5}>
          {pages.isLoading && (
            <Stack role="status" aria-label="Loading the conversation" spacing={1.5}>
              <EntryPlaceholder lines={[84, 56]} />
              <EntryPlaceholder lines={[92, 74, 48]} />
              <EntryPlaceholder lines={[62]} />
            </Stack>
          )}
          {pages.error && <Alert severity="error">{pages.error.message}</Alert>}
          {first && !first.available && (
            <Alert severity="info">
              The conversation cannot be read: {first.reason}
            </Alert>
          )}
          {first?.available && entries.length === 0 && (
            <Typography variant="body2" sx={{ color: "text.secondary" }}>
              No messages yet.
            </Typography>
          )}
          {shown.map((entry, i) => (
            <EntryView key={`${entry.ts ?? ""}-${i}`} entry={entry} />
          ))}
          {first?.available &&
            entries.length > 0 &&
            search.trim() &&
            shown.length === 0 && (
              <Typography variant="body2" sx={{ color: "text.secondary" }}>
                Nothing matches in the loaded part.
              </Typography>
            )}
          {session.controllable ? (
            <ScreenPrompt session={session} />
          ) : (
            pending.length > 0 && <PendingCallCard calls={pending} resumeCommand={session.resume_command} />
          )}
          {first?.available && <Box ref={sentinel} data-testid="conversation-sentinel" aria-hidden="true" sx={{ height: 1 }} />}
          {pages.isFetchingNextPage && (
            <Box role="status" aria-label="Loading more messages">
              <EntryPlaceholder lines={[72, 44]} />
            </Box>
          )}
        </Stack>
        {first?.available && (away || newCount > 0) && (
          // Zero-height and sticky: floats over the bottom of the log without taking room in it.
          <Box sx={{ position: "sticky", bottom: 12, height: 0, display: "flex", justifyContent: "flex-end", alignItems: "flex-end" }}>
            <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
              {newCount > 0 && (
                <Chip size="small" color="info" label={`${newCount} new`} onClick={scrollToBottom} sx={{ bgcolor: "background.paper", boxShadow: 2 }} />
              )}
              <Tooltip title="Scroll to the last loaded message">
                <IconButton
                  size="small"
                  aria-label="Scroll to the last loaded message"
                  onClick={scrollToBottom}
                  sx={{ bgcolor: "background.paper", border: 1, borderColor: "divider", boxShadow: 2, "&:hover": { bgcolor: "background.paper" } }}
                >
                  <KeyboardDoubleArrowDown fontSize="small" />
                </IconButton>
              </Tooltip>
            </Stack>
          </Box>
        )}
        </>
      ) : tab === "changes" ? (
        <SessionChanges session={session} />
      ) : (
        <SessionFacts session={session} />
      )}
    </SidePanel>
  );
}
