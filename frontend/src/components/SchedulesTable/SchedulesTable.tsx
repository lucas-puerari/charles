"use client";

import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";

import { useMemo, type ReactNode } from "react";

import { DataTable, LinkChip, type Column } from "@/ui-kit";
import { RowActions } from "@/ui-kit";
import type { RunOut, ScheduleOut } from "@/lib/api";
import { relativeTime, untilTime } from "@/lib/format";
import { optionsFrom, type FilterDef } from "@/lib/query";
import { lastSkipped, scheduleLabel } from "@/lib/schedule";
import { sessionsUrl } from "@/lib/urls";
import { RunScheduleButton } from "@/components/RunScheduleButton";

const RUN: Record<
  RunOut["status"],
  { label: string; color: "default" | "info" | "success" | "error" }
> = {
  queued: { label: "Starting", color: "default" },
  running: { label: "Working", color: "info" },
  done: { label: "Done", color: "success" },
  failed: { label: "Failed", color: "error" },
};

const lastRunAt = (run: RunOut | null) =>
  run ? (run.finished_at ?? run.created_at) : null;

/** How its last run went: a chip that opens the run's session when it has one. */
function lastResult(s: ScheduleOut) {
  return s.last_run?.session_id ? (
    <Chip
      size="small"
      color={RUN[s.last_run.status].color}
      label={`${RUN[s.last_run.status].label} ↗`}
      component={NextLink}
      href={sessionsUrl(s.last_run.session_id)}
      clickable
      aria-label={`Last run ${RUN[s.last_run.status].label.toLowerCase()}: open its session`}
      onClick={(e) => e.stopPropagation()}
    />
  ) : s.last_run ? (
    <Chip
      size="small"
      color={RUN[s.last_run.status].color}
      label={RUN[s.last_run.status].label}
    />
  ) : (
    <Typography variant="body2" sx={{ color: "text.secondary" }}>
      Not run yet
    </Typography>
  );
}

export function SchedulesTable({
  schedules,
  now,
  onEdit,
  onDelete,
  onToggle,
  toggling = null,
  actions,
}: {
  schedules: ScheduleOut[];
  now?: Date;
  onEdit: (s: ScheduleOut) => void;
  onDelete: (s: ScheduleOut) => void;
  /** Turn a schedule on or off from its row. */
  onToggle: (s: ScheduleOut, enabled: boolean) => void;
  /** The schedule being switched, whose switch waits for the save. */
  toggling?: number | null;
  /** The page's main actions (New ...), on the right of the search and filters. */
  actions?: ReactNode;
}) {
  const columns: Column<ScheduleOut>[] = [
    {
      key: "agent",
      header: "Agent",
      sortValue: (s) => s.agent_name,
      render: (s) => (
        <LinkChip
          href={`/agents?agent=${s.agent_id}`}
          label={`Open agent ${s.agent_name}`}
        >
          {s.agent_name}
        </LinkChip>
      ),
    },
    {
      key: "when",
      header: "When",
      nowrap: true,
      sortValue: (s) => s.every_minutes ?? (s.daily_at ? 24 * 60 : null),
      render: (s) => scheduleLabel(s),
    },
    {
      key: "next",
      header: "Next run",
      nowrap: true,
      hideBelow: "sm",
      sortValue: (s) => (s.enabled ? s.next_run_at : null),
      render: (s) => (
        <span title={s.next_run_at ?? undefined}>
          {s.enabled ? untilTime(s.next_run_at, now) : "-"}
        </span>
      ),
    },
    {
      key: "runs",
      header: "Runs",
      nowrap: true,
      align: "right",
      sortValue: (s) => s.runs,
      render: (s) =>
        s.runs ? (
          <Stack
            direction="row"
            spacing={1}
            sx={{ alignItems: "center", justifyContent: "flex-end" }}>
            <LinkChip
              href={`/sessions?schedule=${s.id}`}
              label={`${s.runs} runs: see their sessions`}
            >
              {s.runs}
            </LinkChip>
          </Stack>
        ) : (
          <Typography variant="body2" sx={{ color: "text.secondary" }}>
            0
          </Typography>
        ),
    },
    {
      key: "result",
      header: "Last result",
      nowrap: true,
      sortValue: (s) => s.last_run?.status,
      // With a session, the result opens it: a failed run is one click from why it failed. A time skipped
      // because nothing changed shows under it, so an idle check is told apart from one that always runs.
      render: (s) => (
        <Stack spacing={0.25} sx={{ alignItems: "flex-start" }}>
          {lastResult(s)}
          {lastSkipped(s) && (
            <Typography variant="caption" sx={{ color: "text.secondary" }}>
              {lastSkipped(s)}
            </Typography>
          )}
        </Stack>
      ),
    },
    {
      key: "last",
      header: "Last run",
      nowrap: true,
      hideBelow: "sm",
      sortValue: (s) => lastRunAt(s.last_run),
      render: (s) => {
        const at = lastRunAt(s.last_run);
        return (
          <span title={at ? new Date(at).toLocaleString() : undefined}>
            {relativeTime(at, now)}
          </span>
        );
      },
    },
    {
      key: "state",
      header: "State",
      nowrap: true,
      sortValue: (s) => (s.enabled ? 0 : 1),
      // The row opens the schedule: the switch only switches.
      render: (s) => (
        <Switch
          size="small"
          checked={s.enabled}
          disabled={toggling === s.id}
          onClick={(e) => e.stopPropagation()}
          onChange={(e) => onToggle(s, e.target.checked)}
          slotProps={{ input: { "aria-label": `Schedule of ${s.agent_name} active` } }}
        />
      ),
    },
  ];
  const filters = useMemo<FilterDef<ScheduleOut>[]>(
    () => [
      {
        key: "agent",
        label: "Agent",
        options: optionsFrom(schedules, (s) => s.agent_name),
        match: (s, v) => s.agent_name === v,
      },
      {
        key: "state",
        label: "State",
        options: [
          { value: "active", label: "Active" },
          { value: "paused", label: "Paused" },
          { value: "failed", label: "Last run failed" },
        ],
        match: (s, v) =>
          v === "failed"
            ? s.last_run?.status === "failed"
            : s.enabled === (v === "active"),
      },
    ],
    [schedules],
  );

  return (
    <DataTable
      toolbar={actions}
      label="Schedules"
      rows={schedules}
      columns={columns}
      rowKey={(s) => s.id}
      searchText={(s) => `${s.agent_name} ${scheduleLabel(s)}`}
      searchPlaceholder="Search schedules"
      filters={filters}
      // No sort until you pick one: rows stay in the server's order (agent, then oldest first), so switching a
      // schedule off or on never moves its row.
      items="schedules"
      onRowClick={onEdit}
      rowActions={(s) => (
        <>
          <RunScheduleButton schedule={s} />
          <RowActions
            what={`schedule of ${s.agent_name}`}
            onEdit={() => onEdit(s)}
            onDelete={() => onDelete(s)}
          />
        </>
      )}
    />
  );
}
