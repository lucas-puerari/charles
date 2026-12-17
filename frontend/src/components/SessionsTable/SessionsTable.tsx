"use client";

import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Typography from "@mui/material/Typography";
import { useMemo } from "react";

import { CopyButton, DataTable, type Column } from "@/ui-kit";
import { SourceChip, TriggerChip } from "@/components/Conversation";

import type { ScheduleOut, SessionOut } from "@/lib/api";
import { LocalPath } from "@/components/LocalPath";
import { modelName, relativeTime, repoOf, sessionName, shortPath, spanSeconds } from "@/lib/format";
import { formatDuration } from "@/lib/insights";
import { optionsFrom, type FilterDef } from "@/lib/query";
import { timingLabel } from "@/lib/schedule";

// Status is always icon-like dot + text label, never color alone.
const STATUS_LABEL: Record<string, string> = {
  running: "Working",
  waiting: "Needs you",
  idle: "Your turn",
  ended: "Ended",
  error: "Error",
};

// One color per state: working (blue), your turn (green), needs you (orange), error (red).
const STATUS_COLOR: Record<string, "info" | "success" | "warning" | "error"> = {
  running: "info",
  idle: "success",
  waiting: "warning",
  error: "error",
};

export function StatusChip({
  status,
  activity,
}: {
  status: string;
  activity: SessionOut["activity"];
}) {
  if (activity === "offline") {
    return (
      <Typography variant="caption" sx={{ color: "text.secondary" }}>Offline
              </Typography>
    );
  }
  const color = STATUS_COLOR[status] ?? "default";
  return (
    <Chip
      size="small"
      color={color}
      label={
        <Box
          component="span"
          sx={{ display: "inline-flex", alignItems: "center", gap: 0.75 }}
        >
          <Box
            component="span"
            aria-hidden
            sx={{
              width: 8,
              height: 8,
              borderRadius: "50%",
              bgcolor: "currentColor",
            }}
          />
          {STATUS_LABEL[status] ?? status}
        </Box>
      }
    />
  );
}

/**
 * Sessions as a table. ``searchable`` adds the search box and the CLI, project and status filters
 * (for long lists such as the history); without it the table is just the rows.
 */
export function SessionsTable({
  sessions,
  now,
  items,
  empty,
  searchable,
  onOpen,
  openId,
  schedules = [],
  initialFilters,
  byProject = true,
}: {
  sessions: SessionOut[];
  now?: Date;
  /** What the rows are, plural and lowercase ("running sessions"): the empty row names them. */
  items: string;
  /** The empty row's text when there are no sessions at all; "No <items> yet." by default. */
  empty?: string;
  searchable?: boolean;
  /** Opens a session (its conversation); the open one is highlighted. */
  onOpen?: (s: SessionOut) => void;
  openId?: number | null;
  /** Adds the Schedule filter (searchable tables), with these names. */
  schedules?: ScheduleOut[];
  initialFilters?: Record<string, string>;
  /** Offers the Project filter (searchable tables); off when the sessions are one project's already. */
  byProject?: boolean;
}) {
  const columns: Column<SessionOut>[] = [
    {
      key: "status",
      header: "Status",
      width: 160,
      sortValue: (s) =>
        s.activity === "offline" ? null : (STATUS_LABEL[s.status] ?? s.status),
      render: (s) => (
        <StatusChip status={s.status} activity={s.activity} />
      ),
    },
    {
      key: "cli",
      header: "CLI",
      sortValue: (s) => s.cli,
      render: (s) => (
        <>
          <Typography variant="body2">{s.cli}</Typography>
        </>
      ),
    },
    {
      key: "model",
      header: "Model",
      hideBelow: "sm",
      sortValue: (s) => modelName(s.model),
      render: (s) => (
        // One line: "GPT-6.2-Sol" would otherwise break at its hyphens.
        <Box component="span" title={s.model ?? undefined} sx={{ whiteSpace: "nowrap" }}>
          {modelName(s.model)}
        </Box>
      ),
    },
    {
      key: "project",
      header: "Project",
      sortValue: (s) => shortPath(s.project_dir),
      // Capped: a long path would otherwise take the room of the title, the column that says what the session is.
      render: (s) => (
        <Box
          component="span"
          title={s.project_dir ?? undefined}
          sx={{ display: "block", maxWidth: 200, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
        >
          <LocalPath path={s.project_dir}>{shortPath(s.project_dir)}</LocalPath>
        </Box>
      ),
    },
    {
      key: "title",
      header: "Title",
      hideBelow: "md",
      grow: true,
      render: (s) => {
        const name = sessionName(s);
        return (
          <Box component="span" title={name.text} sx={name.fallback ? { color: "text.secondary" } : undefined}>
            {name.text}
          </Box>
        );
      },
    },
    {
      key: "trigger",
      header: "Trigger",
      hideBelow: "md",
      sortValue: (s) => s.trigger,
      render: (s) => <TriggerChip trigger={s.trigger} />,
    },
    {
      key: "source",
      header: "Source",
      hideBelow: "md",
      sortValue: (s) => s.source,
      render: (s) => <SourceChip source={s.source} />,
    },
    {
      key: "turns",
      header: "Turns",
      align: "right",
      sortValue: (s) => s.turns,
      render: (s) => s.turns,
    },
    {
      // First to last activity: a running session's duration so far, not counting idle time since.
      key: "duration",
      header: "Duration",
      align: "right",
      hideBelow: "sm",
      nowrap: true,
      sortValue: (s) => spanSeconds(s.started_at, s.last_event_at),
      render: (s) => formatDuration(spanSeconds(s.started_at, s.last_event_at)),
    },
    {
      key: "last",
      header: "Last activity",
      align: "right",
      sortValue: (s) => s.last_event_at,
      render: (s) => relativeTime(s.last_event_at, now),
    },
  ];
  const filters = useMemo<FilterDef<SessionOut>[]>(
    () =>
      searchable
        ? [
            {
              key: "cli",
              label: "CLI",
              options: optionsFrom(sessions, (s) => s.cli),
              match: (s, v) => s.cli === v,
            },
            ...(byProject
              ? [
            {
              key: "project",
              label: "Project",
              // By repository: a run's worktree is its repo, not one more option per run.
              options: optionsFrom(sessions, (s) => repoOf(s.project_dir), shortPath),
              match: (s: SessionOut, v: string) => repoOf(s.project_dir) === v,
            },
                ]
              : []),
            ...(schedules.length
              ? [
                  {
                    key: "schedule",
                    label: "Schedule",
                    options: schedules.map((sch) => ({
                      value: String(sch.id),
                      label: `${sch.agent_name} · ${timingLabel(sch)}`,
                    })),
                    match: (s: SessionOut, v: string) =>
                      String(s.schedule_id) === v,
                  },
                ]
              : []),
            {
              key: "trigger",
              label: "Trigger",
              options: [
                { value: "manual", label: "Manual" },
                { value: "automatic", label: "Automatic" },
              ],
              match: (s, v) => s.trigger === v,
            },
            {
              key: "source",
              label: "Source",
              options: [
                { value: "external", label: "charles run" },
                { value: "internal", label: "Internal" },
              ],
              match: (s, v) => s.source === v,
            },
          ]
        : [],
    [sessions, searchable, schedules, byProject],
  );

  return (
    <DataTable
      rows={sessions}
      columns={columns}
      rowKey={(s) => s.id}
      searchText={
        searchable
          ? (s) =>
              `${s.title ?? s.first_prompt ?? ""} ${s.project_dir ?? ""} ${s.cli} ${s.model ?? ""}`
          : undefined
      }
      searchPlaceholder="Search title, project, model"
      filters={filters}
      initialSort={{ key: "last", dir: "desc" }}
      initialFilters={initialFilters}
      items={items}
      empty={empty}
      rowActions={(s) =>
        s.resume_command ? (
          <CopyButton text={s.resume_command} label="Copy resume command" />
        ) : null
      }
      onRowClick={onOpen}
      selectedKey={openId}
    />
  );
}
