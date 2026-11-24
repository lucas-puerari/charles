"use client";

import ScheduleOutlined from "@mui/icons-material/ScheduleOutlined";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { CardSection, FormPanel, LinkChip } from "@/ui-kit";
import { api, type ScheduleIn, type ScheduleOut } from "@/lib/api";
import { modelName } from "@/lib/format";
import { RunScheduleButton } from "@/components/RunScheduleButton";
import {
  timingFromForm,
  timingLabel,
  timingProblem,
  timingToForm,
  type TimingForm,
} from "@/lib/schedule";

const EMPTY: ScheduleIn = {
  agent_id: 0,
  every_minutes: 60,
  daily_at: null,
  enabled: true,
};

/** One click for the usual timings. */
const EVERY_PRESETS: {
  label: string;
  amount: number;
  unit: TimingForm["unit"];
}[] = [
  { label: "15 min", amount: 15, unit: "minutes" },
  { label: "30 min", amount: 30, unit: "minutes" },
  { label: "1 h", amount: 1, unit: "hours" },
  { label: "6 h", amount: 6, unit: "hours" },
  { label: "12 h", amount: 12, unit: "hours" },
];
const DAILY_PRESETS = ["08:00", "09:00", "13:00", "18:00"];

function toIn(s: ScheduleOut): ScheduleIn {
  const { agent_id, every_minutes, daily_at, enabled } = s;
  return { agent_id, every_minutes, daily_at, enabled };
}

/** Create (no ``schedule``) or edit a schedule. The first run is at its first time, never right away. */
export function ScheduleDialog({
  schedule,
  onClose,
}: {
  schedule: ScheduleOut | null;
  onClose: () => void;
}) {
  const initial = schedule ? toIn(schedule) : EMPTY;
  const [form, setForm] = useState<ScheduleIn>(initial);
  const [timing, setTiming] = useState<TimingForm>(timingToForm(initial));
  const queryClient = useQueryClient();
  const agents = useQuery({ queryKey: ["agents"], queryFn: api.agents });
  const save = useMutation({
    mutationFn: (body: ScheduleIn) =>
      schedule
        ? api.updateSchedule(schedule.id, body)
        : api.createSchedule(body),
    meta: { success: schedule ? "Schedule saved" : "Schedule created" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["schedules"] });
      onClose();
    },
  });
  const setTime = (patch: Partial<TimingForm>) =>
    setTiming((t) => ({ ...t, ...patch }));
  const problem = timingProblem(timing);
  const noAgents = agents.data?.length === 0;
  const agent = agents.data?.find((a) => a.id === form.agent_id);
  const current = { ...form, ...timingFromForm(timing) };
  const dirty =
    current.agent_id !== initial.agent_id ||
    current.enabled !== initial.enabled ||
    current.every_minutes !== initial.every_minutes ||
    current.daily_at !== initial.daily_at;

  const sameEvery = (p: (typeof EVERY_PRESETS)[number]) =>
    timing.amount === p.amount && timing.unit === p.unit;

  return (
    <FormPanel
      overline="Schedule"
      icon={<ScheduleOutlined fontSize="small" />}
      title={
        schedule ? `Edit schedule of ${schedule.agent_name}` : "New schedule"
      }
      onClose={onClose}
      onSubmit={() => save.mutate(current)}
      canSubmit={form.agent_id > 0 && !problem}
      submitting={save.isPending}
      dirty={dirty}
      footerStart={schedule && <RunScheduleButton schedule={schedule} variant="button" />}
    >
      {/* The whole schedule in one sentence, kept up to date while you edit. */}
      <Box sx={{ bgcolor: "action.hover", borderRadius: 1.5, px: 2, py: 1.5 }}>
        <Stack direction="row" spacing={1} alignItems="center">
          <Typography variant="body1" sx={{ flex: 1 }}>
            {agent ? (
              <>
                Runs <strong>{agent.name}</strong>{" "}
                {problem
                  ? "…"
                  : timingLabel(current).replace(/^E/, "e").replace(/^D/, "d")}
              </>
            ) : (
              "Pick the agent to run"
            )}
          </Typography>
          <Chip
            size="small"
            color={form.enabled ? "success" : "warning"}
            label={form.enabled ? "Active" : "Paused"}
          />
        </Stack>
        <Typography variant="caption" color="text.secondary">
          The first run is at the first time after saving, never right away.
        </Typography>
      </Box>

      <CardSection title="Agent">
        {noAgents ? (
          <Alert severity="info">
            Create an agent first, in <Link href="/agents">Agents</Link>.
          </Alert>
        ) : (
          <TextField
            select
            label="Agent"
            value={form.agent_id || ""}
            onChange={(e) =>
              setForm((f) => ({ ...f, agent_id: Number(e.target.value) }))
            }
            required
            helperText="It can work on any repository of the workspace"
          >
            {(agents.data ?? []).map((a) => (
              <MenuItem key={a.id} value={a.id}>
                {a.name}
              </MenuItem>
            ))}
          </TextField>
        )}
        {agent && (
          <Stack
            direction="row"
            spacing={0.75}
            useFlexGap
            flexWrap="wrap"
            alignItems="center"
            aria-label="Agent setup"
          >
            <LinkChip
              href={`/prompts?id=${agent.prompt_id}`}
              label={`Open prompt ${agent.prompt_name}`}
            >
              {agent.prompt_name}
            </LinkChip>
            <Chip size="small" variant="outlined" label={agent.cli} />
            <Chip
              size="small"
              variant="outlined"
              label={agent.model ? modelName(agent.model) : "Default model"}
            />
            <Chip
              size="small"
              variant="outlined"
              label={agent.effort ? `Effort ${agent.effort}` : "Default effort"}
            />
          </Stack>
        )}
      </CardSection>

      <CardSection title="Repeat">
        <ToggleButtonGroup
          exclusive
          fullWidth
          size="small"
          value={timing.mode}
          onChange={(_e, mode: TimingForm["mode"] | null) =>
            mode && setTime({ mode })
          }
          aria-label="When"
        >
          <ToggleButton value="every">Every interval</ToggleButton>
          <ToggleButton value="daily">Once a day</ToggleButton>
        </ToggleButtonGroup>
        {timing.mode === "every" ? (
          <>
            <Stack direction="row" spacing={1.5} alignItems="flex-start">
              <TextField
                label="Interval"
                type="number"
                value={timing.amount}
                onChange={(e) => setTime({ amount: Number(e.target.value) })}
                error={problem !== null}
                helperText={problem ?? undefined}
                slotProps={{ htmlInput: { min: 1 } }}
                sx={{ flex: 1 }}
              />
              <TextField
                select
                label="Unit"
                value={timing.unit}
                onChange={(e) =>
                  setTime({ unit: e.target.value as TimingForm["unit"] })
                }
                sx={{ flex: 1 }}
              >
                <MenuItem value="minutes">minutes</MenuItem>
                <MenuItem value="hours">hours</MenuItem>
              </TextField>
            </Stack>
            <Stack direction="row" spacing={0.75} useFlexGap flexWrap="wrap">
              {EVERY_PRESETS.map((p) => (
                <Chip
                  key={p.label}
                  size="small"
                  label={p.label}
                  clickable
                  color={sameEvery(p) ? "primary" : "default"}
                  variant={sameEvery(p) ? "filled" : "outlined"}
                  onClick={() => setTime({ amount: p.amount, unit: p.unit })}
                />
              ))}
            </Stack>
          </>
        ) : (
          <>
            <TextField
              label="Time"
              type="time"
              value={timing.dailyAt}
              onChange={(e) => setTime({ dailyAt: e.target.value })}
              error={problem !== null}
              helperText={problem ?? "Local time of this computer"}
            />
            <Stack direction="row" spacing={0.75} useFlexGap flexWrap="wrap">
              {DAILY_PRESETS.map((t) => (
                <Chip
                  key={t}
                  size="small"
                  label={t}
                  clickable
                  color={timing.dailyAt === t ? "primary" : "default"}
                  variant={timing.dailyAt === t ? "filled" : "outlined"}
                  onClick={() => setTime({ dailyAt: t })}
                />
              ))}
            </Stack>
          </>
        )}
      </CardSection>

      <CardSection title="State">
        <Stack direction="row" spacing={2} alignItems="center">
          <Box sx={{ flex: 1 }}>
            <Typography variant="body2" fontWeight={600}>
              {form.enabled ? "Active" : "Paused"}
            </Typography>
            <Typography
              variant="caption"
              color="text.secondary"
              component="div"
            >
              One run at a time: if the previous run is still going when the
              next one is due, that one is skipped.
            </Typography>
          </Box>
          <Switch
            checked={form.enabled}
            onChange={(e) =>
              setForm((f) => ({ ...f, enabled: e.target.checked }))
            }
            slotProps={{ input: { "aria-label": "Active" } }}
          />
        </Stack>
      </CardSection>
    </FormPanel>
  );
}
