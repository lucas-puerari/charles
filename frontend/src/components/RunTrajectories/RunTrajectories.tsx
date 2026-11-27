"use client";

import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useState, type ReactNode } from "react";

import type { AgentPatternsOut, FailureSignatureOut, RunTrajectoryOut, StepCategory, StepOut, TrajectoriesOut } from "@/lib/api";
import { formatFull, relativeTime } from "@/lib/format";
import { formatRate, rate } from "@/lib/insights";
import { DataTable, Section, StepLegend, StepStrip, type Column, type StepTone } from "@/ui-kit";

const NO_AGENT = "No agent";

const CATEGORY: Record<StepCategory, { label: string; tone: StepTone }> = {
  prompt: { label: "Prompt", tone: "outline" },
  read: { label: "Read", tone: "blue" },
  edit: { label: "Edit", tone: "aqua" },
  git: { label: "Git", tone: "aqua" },
  provider: { label: "Provider CLI", tone: "aqua" },
  shell: { label: "Command", tone: "aqua" },
  agent: { label: "Subagent", tone: "aqua" },
  other: { label: "Other tool", tone: "aqua" },
  test: { label: "Check", tone: "yellow" },
};

const LEGEND: { tone: StepTone; label: string }[] = [
  { tone: "outline", label: "Prompt" },
  { tone: "blue", label: "Read" },
  { tone: "aqua", label: "Act (edit, command, git, provider)" },
  { tone: "yellow", label: "Check (tests, lint, types)" },
  { tone: "alert", label: "Failed" },
];

const stripStep = (s: StepOut) => {
  const { label, tone } = CATEGORY[s.category];
  return s.failed ? { tone: "alert" as const, label: `${label} failed: ${s.signature ?? "no reason"}` } : { tone, label };
};

const runsOf = (n: number, of: number) => (n ? `${formatFull(n)} (${formatRate(rate(n, of))})` : "0");

const AGENT_COLUMNS: Column<AgentPatternsOut>[] = [
  { key: "agent", header: "Agent", render: (a) => a.agent, grow: true },
  { key: "runs", header: "Runs", render: (a) => formatFull(a.runs), align: "right" },
  { key: "steps", header: "Median steps", render: (a) => formatFull(a.median_steps), align: "right", nowrap: true },
  {
    key: "failed",
    header: "Failed steps",
    render: (a) => runsOf(a.failed_steps, a.steps),
    align: "right",
    nowrap: true,
  },
  { key: "repeated", header: "Same failure again", render: (a) => runsOf(a.repeated_failures, a.runs), align: "right", nowrap: true, hideBelow: "md" },
  { key: "handed", header: "Handed back", render: (a) => runsOf(a.handed_back, a.runs), align: "right", nowrap: true, hideBelow: "md" },
  { key: "loops", header: "Fix loops", render: (a) => runsOf(a.fix_loops, a.runs), align: "right", nowrap: true, hideBelow: "sm" },
];

const SIGNATURE_COLUMNS: Column<FailureSignatureOut>[] = [
  {
    key: "failure",
    header: "Failure",
    grow: true,
    render: (s) => (
      <Typography variant="body2" noWrap title={s.signature} sx={{ fontFamily: "monospace" }}>
        {s.signature}
      </Typography>
    ),
  },
  { key: "runs", header: "Runs", render: (s) => formatFull(s.runs), align: "right" },
  { key: "count", header: "Times", render: (s) => formatFull(s.count), align: "right" },
  { key: "agents", header: "Agents", render: (s) => s.agents.join(", "), nowrap: true, hideBelow: "sm" },
];

function summary(run: RunTrajectoryOut): string {
  const failed = run.steps.filter((s) => s.failed).length;
  const shown = run.total > run.steps.length ? `, first ${String(run.steps.length)} shown` : "";
  return `${String(run.total)} steps, ${String(failed)} failed${shown}`;
}

const RUN_COLUMNS: Column<RunTrajectoryOut>[] = [
  {
    key: "run",
    header: "Run",
    grow: true,
    render: (r) => (
      <>
        <Typography variant="body2" noWrap>
          {r.title}
        </Typography>
        {/* The strip wraps: it may be wider than the cell's text, never wider than the table. */}
        <Box sx={{ whiteSpace: "normal" }}>
          <StepStrip label={`Steps of ${r.title}`} summary={summary(r)} steps={r.steps.map(stripStep)} />
        </Box>
      </>
    ),
  },
  { key: "steps", header: "Steps", render: (r) => formatFull(r.total), align: "right" },
  { key: "agent", header: "Agent", render: (r) => r.agent ?? NO_AGENT, nowrap: true, hideBelow: "sm" },
  { key: "when", header: "Ended", render: (r) => relativeTime(r.finished_at), nowrap: true, hideBelow: "md" },
];

function Panel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return (
    <Box sx={{ minWidth: 0 }}>
      <Stack direction="row" alignItems="center" spacing={1}>
        <Typography variant="overline" component="h3" color="text.secondary" sx={{ flex: 1 }}>
          {title}
        </Typography>
        {action}
      </Stack>
      {children}
    </Box>
  );
}

/**
 * The Analytics page's trajectories: what the period's finished runs did step by step, per agent, the failures that
 * keep coming back, and the latest runs' steps. Picking an agent's row keeps the latest runs to that agent.
 */
export function RunTrajectories({ data, onOpenSession }: { data: TrajectoriesOut; onOpenSession: (id: number) => void }) {
  const [agent, setAgent] = useState<string | null>(null);
  const recent = agent === null ? data.recent : data.recent.filter((r) => (r.agent ?? NO_AGENT) === agent);
  const note =
    data.unreadable > 0 ? (
      <Typography variant="body2" color="text.secondary">{`${formatFull(data.unreadable)} could not be read`}</Typography>
    ) : undefined;

  return (
    <Section title="Trajectories" count={data.runs} note={note}>
      <Stack spacing={3}>
        <Typography variant="caption" color="text.secondary">
          Read from the conversations of the runs that ended in the period. A command that only found nothing (exit code 1
          of grep, ls and the like) does not count as failed.
        </Typography>
        <Panel title="Patterns by agent">
          <DataTable
            label="Step patterns by agent"
            rows={data.by_agent}
            columns={AGENT_COLUMNS}
            rowKey={(a) => a.agent}
            items="agents"
            empty="No finished runs in this period."
            onRowClick={(a) => setAgent(agent === a.agent ? null : a.agent)}
            selectedKey={agent}
          />
        </Panel>
        <Panel title="Recurring failures">
          <DataTable
            label="Recurring failures"
            rows={data.signatures}
            columns={SIGNATURE_COLUMNS}
            rowKey={(s) => s.signature}
            items="failures"
            empty="No failed steps in this period."
          />
        </Panel>
        <Panel
          title={agent === null ? "Latest runs" : `Latest runs of ${agent}`}
          action={
            agent !== null && (
              <Button size="small" onClick={() => setAgent(null)}>
                All agents
              </Button>
            )
          }
        >
          <Stack spacing={1}>
            <StepLegend items={LEGEND} />
            <DataTable
              label="Latest runs' steps"
              rows={recent}
              columns={RUN_COLUMNS}
              rowKey={(r) => r.id}
              items="runs"
              empty="No finished runs in this period."
              onRowClick={(r) => onOpenSession(r.session_id)}
            />
          </Stack>
        </Panel>
      </Stack>
    </Section>
  );
}
