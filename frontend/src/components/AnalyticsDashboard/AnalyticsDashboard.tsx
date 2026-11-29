"use client";

import InfoOutlined from "@mui/icons-material/InfoOutlined";
import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

import { BarList, ColumnChart, DataTable, Section, StatTile, type Column } from "@/ui-kit";
import type { FailedRunOut, InsightsOut, KindFlowOut, PromptVersionRunsOut, RunGroupOut, TopSessionOut, UsageRow } from "@/lib/api";
import { formatCompact, formatCost, formatFull, formatShare, modelName, relativeTime, sessionName, shortPath } from "@/lib/format";
import {
  cacheShare,
  fillDays,
  formatDay,
  formatDelta,
  formatDuration,
  formatMoney,
  formatRate,
  projectName,
  rate,
} from "@/lib/insights";

// The theme is mono: marks are ink, and color only says a state (a run that succeeded or failed).
const INK = "var(--mui-palette-text-primary)";
const RUN_SERIES = [
  { key: "done", label: "Succeeded", color: "var(--mui-palette-success-main)" },
  { key: "failed", label: "Failed", color: "var(--mui-palette-error-main)" },
];

const GRID = { display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", md: "repeat(3, minmax(0, 1fr))" } } as const;

/** A panel of a section. ``info``: how to read it, behind an icon next to the title (on hover or focus). */
function Panel({ title, info, children }: { title: string; info?: string; children: ReactNode }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Stack direction="row" spacing={0.5} alignItems="center">
        <Typography variant="overline" component="h3" color="text.secondary">
          {title}
        </Typography>
        {info && (
          // Focusable, so the keyboard reaches the tooltip too; it names the icon for screen readers.
          <Tooltip title={info}>
            <Box component="span" tabIndex={0} sx={{ display: "inline-flex", color: "text.secondary" }}>
              <InfoOutlined sx={{ fontSize: 16 }} />
            </Box>
          </Tooltip>
        )}
      </Stack>
      {children}
    </Box>
  );
}

const costBars = (rows: readonly UsageRow[], name: (key: string) => string) =>
  rows.map((r) => ({ key: r.key, label: name(r.key), value: r.cost, display: formatCost(r.cost) }));

const failedOf = (r: { runs: number; failed: number }) =>
  r.failed ? `${String(r.failed)} (${formatRate(rate(r.failed, r.runs))})` : "0";

const AGENT_COLUMNS: Column<RunGroupOut>[] = [
  { key: "agent", header: "Agent", render: (r) => r.key, grow: true },
  { key: "runs", header: "Runs", render: (r) => formatFull(r.runs), align: "right" },
  { key: "failed", header: "Failed", render: failedOf, align: "right", nowrap: true },
  { key: "time", header: "Median time", render: (r) => formatDuration(r.median_seconds), align: "right", nowrap: true },
  { key: "cost", header: "Cost", render: (r) => formatCost(r.cost), align: "right" },
];

const PROMPT_COLUMNS: Column<PromptVersionRunsOut>[] = [
  { key: "prompt", header: "Prompt", render: (r) => r.prompt, grow: true },
  { key: "version", header: "Version", render: (r) => `v${String(r.version)}`, align: "right" },
  { key: "runs", header: "Runs", render: (r) => formatFull(r.runs), align: "right" },
  { key: "failed", header: "Failed", render: failedOf, align: "right", nowrap: true },
];

const FAILURE_COLUMNS: Column<FailedRunOut>[] = [
  { key: "when", header: "When", render: (r) => relativeTime(r.finished_at), nowrap: true },
  {
    key: "run",
    header: "Run",
    grow: true,
    render: (r) => (
      <>
        <Typography variant="body2" noWrap>
          {r.title}
        </Typography>
        <Typography variant="caption" color="text.secondary" noWrap component="p">
          {r.result ?? "No reason recorded"}
        </Typography>
      </>
    ),
  },
  { key: "agent", header: "Agent", render: (r) => r.agent ?? "-", nowrap: true, hideBelow: "sm" },
  { key: "time", header: "Duration", render: (r) => formatDuration(r.seconds), align: "right", nowrap: true, hideBelow: "sm" },
];

const sessionColumns: Column<TopSessionOut>[] = [
  {
    key: "session",
    header: "Session",
    grow: true,
    render: (s) => {
      const name = sessionName(s);
      return (
        <Typography variant="body2" noWrap color={name.fallback ? "text.secondary" : undefined}>
          {name.text}
        </Typography>
      );
    },
  },
  { key: "project", header: "Project", render: (s) => shortPath(s.project_dir), nowrap: true, hideBelow: "md" },
  { key: "time", header: "Duration", render: (s) => formatDuration(s.seconds), align: "right", nowrap: true, hideBelow: "sm" },
  { key: "requests", header: "Requests", render: (s) => formatFull(s.requests), align: "right" },
  { key: "read", header: "Cache read", render: (s) => formatCompact(s.cache_read), align: "right" },
  { key: "share", header: "Share", render: (s) => formatShare(s.share), align: "right" },
];

/**
 * The Analytics page's content for one period: headline numbers, then usage, runs, the inbox and the sessions
 * that re-read the most context. ``kindLabels`` names the inbox kinds; ``today`` ends the period's day axis.
 */
export function AnalyticsDashboard({
  data,
  kindLabels,
  onOpenSession,
  today = new Date(),
}: {
  data: InsightsOut;
  kindLabels: Readonly<Record<string, string>>;
  onOpenSession: (id: number) => void;
  today?: Date;
}) {
  const { totals, previous, runs, inbox, decisions } = data;
  const vs = (delta: string | null) => {
    if (delta === "new") return `None in the previous ${String(data.days)} days`;
    return delta ? `${delta} vs previous ${String(data.days)} days` : null;
  };
  const tokens = (u: UsageRow) => u.tokens_in + u.tokens_out;
  const days = fillDays(data.daily, data.days, today);
  const runDays = fillDays(runs.daily, data.days, today);
  const kindColumns: Column<KindFlowOut>[] = [
    { key: "kind", header: "Kind", render: (k) => kindLabels[k.kind] ?? k.kind, grow: true },
    { key: "arrived", header: "Arrived", render: (k) => formatFull(k.arrived), align: "right" },
    { key: "resolved", header: "Resolved", render: (k) => formatFull(k.resolved), align: "right" },
    { key: "open", header: "Open now", render: (k) => formatFull(k.open), align: "right" },
  ];

  return (
    <Stack spacing={4}>
      <Box sx={{ display: "grid", gap: 1, gridTemplateColumns: "repeat(auto-fill, minmax(180px, 1fr))" }}>
        <StatTile label="Cost" value={formatMoney(totals.cost)} delta={vs(formatDelta(totals.cost, previous.cost))} hint="At API list prices" />
        <StatTile
          label="Tokens"
          value={formatCompact(tokens(totals))}
          delta={vs(formatDelta(tokens(totals), tokens(previous)))}
          hint={`${formatRate(cacheShare(totals))} of input from cache`}
        />
        <StatTile
          label="Runs"
          value={formatFull(runs.runs)}
          hint={`${formatRate(rate(runs.done, runs.done + runs.failed))} succeeded, ${formatFull(runs.scheduled)} scheduled`}
        />
        <StatTile label="Median run" value={formatDuration(runs.median_seconds)} hint={`Waited ${formatDuration(runs.median_wait_seconds)} to start`} />
        <StatTile
          label="Inbox resolved"
          value={formatFull(inbox.resolved)}
          hint={`${formatFull(inbox.arrived)} arrived, ${formatFull(inbox.open)} open now`}
        />
        <StatTile
          label="Decisions"
          value={formatFull(decisions.asked)}
          hint={`${formatDuration(decisions.median_resolve_seconds)} to resolve, ${formatFull(decisions.open)} open`}
        />
      </Box>

      <Section title="Usage">
        <Stack spacing={3}>
          <Panel
            title="Cost per day"
            info="Cost is booked on the day Charles reads or prices it: sessions priced after the fact land on that day."
          >
            <ColumnChart
              label="Cost per day"
              series={[{ key: "cost", label: "Cost", color: INK }]}
              data={days.map(({ day, row }) => ({ key: day, label: formatDay(day), values: [row?.cost ?? 0] }))}
              format={formatMoney}
            />
          </Panel>
          <Box sx={GRID}>
            <Panel title="By project" info="Main checkouts only: a worktree's cost counts for its main checkout.">
              <BarList label="Cost by project" bars={costBars(data.by_project, projectName)} />
            </Panel>
            <Panel title="By model">
              <BarList label="Cost by model" bars={costBars(data.by_model, modelName)} />
            </Panel>
            <Panel title="By CLI">
              <BarList label="Cost by CLI" bars={costBars(data.by_cli, (k) => k)} />
            </Panel>
          </Box>
        </Stack>
      </Section>

      <Section title="Runs" count={runs.runs} note={runs.active ? <Typography variant="body2" color="text.secondary">{`${String(runs.active)} in progress`}</Typography> : undefined}>
        <Stack spacing={3}>
          <Panel title="Runs per day">
            <ColumnChart
              label="Runs per day"
              series={RUN_SERIES}
              data={runDays.map(({ day, row }) => ({ key: day, label: formatDay(day), values: [row?.done ?? 0, row?.failed ?? 0] }))}
              format={formatFull}
            />
          </Panel>
          <Panel title="By agent">
            <DataTable label="Runs by agent" rows={runs.by_agent} columns={AGENT_COLUMNS} rowKey={(r) => r.key} items="runs" empty="No runs in this period." />
          </Panel>
          <Panel title="By prompt version">
            <DataTable
              label="Runs by prompt version"
              rows={runs.by_prompt}
              columns={PROMPT_COLUMNS}
              rowKey={(r) => `${r.prompt}@${String(r.version)}`}
              items="prompt versions"
              empty="No runs from a saved prompt in this period."
            />
          </Panel>
          <Panel title="Latest failures">
            <DataTable label="Latest failed runs" rows={runs.recent_failures} columns={FAILURE_COLUMNS} rowKey={(r) => r.id} items="failed runs" empty="No failed runs in this period." />
          </Panel>
        </Stack>
      </Section>

      <Section
        title="Inbox"
        note={
          <Typography variant="body2" color="text.secondary">
            {`Median ${formatDuration(inbox.median_open_seconds)} from arrival to leaving the inbox`}
          </Typography>
        }
      >
        <DataTable label="Inbox by kind" rows={inbox.by_kind} columns={kindColumns} rowKey={(k) => k.kind} items="inbox items" empty="No inbox items in this period." />
      </Section>

      <Section title="Context re-read">
        <DataTable
          label="Sessions that re-read the most context"
          rows={data.top_sessions}
          columns={sessionColumns}
          rowKey={(s) => s.id}
          items="sessions"
          empty="No sessions in this period."
          onRowClick={(s) => onOpenSession(s.id)}
        />
      </Section>
    </Stack>
  );
}
