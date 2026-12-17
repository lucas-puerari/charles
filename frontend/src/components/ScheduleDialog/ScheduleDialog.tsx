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
  hoursProblem,
  lastSkipped,
  RUN_MINUTES,
  runMinutesProblem,
  sameSchedule,
  scheduleIn,
  scheduleLabel,
  timingFromForm,
  timingProblem,
  timingToForm,
  type TimingForm,
} from "@/lib/schedule";

const EMPTY: ScheduleIn = {
  agent_id: 0,
  every_minutes: 60,
  daily_at: null,
  enabled: true,
  active_from: null,
  active_to: null,
  weekdays_only: false,
  change_command: null,
  max_run_minutes: null,
};
const MONO = "ui-monospace, SFMono-Regular, Menlo, monospace";
/** The usual working day, offered when active hours are turned on. */
const DEFAULT_HOURS = { active_from: "07:00", active_to: "20:00" };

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

/** A setting turned on or off, said in a title and a line under it. */
function SwitchRow({
  title,
  caption,
  checked,
  onChange,
}: {
  title: string;
  caption: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
      <Box sx={{ flex: 1 }}>
        <Typography variant="body2" sx={{ fontWeight: 600 }}>
          {title}
        </Typography>
        <Typography variant="caption" component="div" sx={{ color: "text.secondary" }}>
          {caption}
        </Typography>
      </Box>
      <Switch
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        slotProps={{ input: { "aria-label": title } }}
      />
    </Stack>
  );
}

/** Create (no ``schedule``) or edit a schedule. The first run is at its first time, never right away. */
export function ScheduleDialog({
  schedule,
  onClose,
}: {
  schedule: ScheduleOut | null;
  onClose: () => void;
}) {
  const initial = schedule ? scheduleIn(schedule) : EMPTY;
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
  const every = timing.mode === "every";
  // Active hours belong to an interval: a daily time sends none.
  const hours = every ? hoursProblem(form.active_from, form.active_to) : null;
  const limit = runMinutesProblem(form.max_run_minutes);
  const noAgents = agents.data?.length === 0;
  const agent = agents.data?.find((a) => a.id === form.agent_id);
  const current: ScheduleIn = {
    ...form,
    ...timingFromForm(timing),
    ...(every ? {} : { active_from: null, active_to: null }),
  };
  const dirty = !sameSchedule(current, initial);
  const skipped = schedule && lastSkipped(schedule);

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
      canSubmit={form.agent_id > 0 && !problem && !hours && !limit}
      submitting={save.isPending}
      dirty={dirty}
      footerStart={
        schedule && <RunScheduleButton schedule={schedule} variant="button" />
      }
    >
      {/* The whole schedule in one sentence, kept up to date while you edit. */}
      <Box sx={{ bgcolor: "action.hover", borderRadius: 1.5, px: 2, py: 1.5 }}>
        <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
          <Typography variant="body1" sx={{ flex: 1 }}>
            {agent ? (
              <>
                Runs <strong>{agent.name}</strong>{" "}
                {problem || hours
                  ? "…"
                  : scheduleLabel(current)
                      .replace(/^E/, "e")
                      .replace(/^D/, "d")}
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
        <Typography variant="caption" sx={{ color: "text.secondary" }}>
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
            aria-label="Agent setup"
            sx={{ flexWrap: "wrap", alignItems: "center" }}>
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
            <Stack direction="row" spacing={1.5} sx={{ alignItems: "flex-start" }}>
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
            <Stack direction="row" spacing={0.75} useFlexGap sx={{ flexWrap: "wrap" }}>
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
            <Stack direction="row" spacing={0.75} useFlexGap sx={{ flexWrap: "wrap" }}>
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

      <CardSection title="Hours and days">
        {every && (
          <>
            <SwitchRow
              title="Only between set hours"
              caption="A time outside them waits for the next opening, and the interval restarts from there. Run now ignores them."
              checked={form.active_from !== null}
              onChange={(on) =>
                setForm((f) => ({
                  ...f,
                  ...(on
                    ? DEFAULT_HOURS
                    : { active_from: null, active_to: null }),
                }))
              }
            />
            {form.active_from !== null && (
              <Stack direction="row" spacing={1.5} sx={{ alignItems: "flex-start" }}>
                <TextField
                  label="From"
                  type="time"
                  value={form.active_from}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, active_from: e.target.value }))
                  }
                  error={hours !== null}
                  helperText={hours ?? "Local time of this computer"}
                  sx={{ flex: 1 }}
                />
                <TextField
                  label="To"
                  type="time"
                  value={form.active_to}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, active_to: e.target.value }))
                  }
                  error={hours !== null}
                  helperText="Not included: the last run starts before it"
                  sx={{ flex: 1 }}
                />
              </Stack>
            )}
          </>
        )}
        <SwitchRow
          title="Weekdays only"
          caption="Saturday and Sunday are skipped: their times move to Monday."
          checked={form.weekdays_only}
          onChange={(on) => setForm((f) => ({ ...f, weekdays_only: on }))}
        />
      </CardSection>

      <CardSection title="Only when something changed">
        <TextField
          label="Run only when this command's output changes"
          placeholder="glab api 'projects/:id/merge_requests?state=opened'"
          value={form.change_command ?? ""}
          onChange={(e) =>
            setForm((f) => ({ ...f, change_command: e.target.value || null }))
          }
          multiline
          minRows={1}
          slotProps={{
            htmlInput: {
              maxLength: 1000,
              style: { fontFamily: MONO, fontSize: 13 },
            },
          }}
          helperText="Optional. It runs in the first workspace folder before each scheduled time, and its output is compared with the one before the last run: the same output after a run that went well skips this time. If it fails, the run happens. At least one run every 2 hours. Run now ignores it."
        />
        {skipped && (
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            {skipped}
          </Typography>
        )}
      </CardSection>

      <CardSection title="Run limit">
        <TextField
          label="Longest run (minutes)"
          type="number"
          placeholder="No limit"
          value={form.max_run_minutes ?? ""}
          onChange={(e) =>
            setForm((f) => ({
              ...f,
              max_run_minutes:
                e.target.value === "" ? null : Number(e.target.value),
            }))
          }
          error={limit !== null}
          slotProps={{
            htmlInput: { min: RUN_MINUTES.min, max: RUN_MINUTES.max, step: 5 },
          }}
          helperText={
            limit ??
            "Optional. A run still going after this long is closed as failed, with its last screen: a run stuck on a hung CLI or network call would otherwise keep this schedule busy and skip its times."
          }
        />
      </CardSection>

      <CardSection title="State">
        <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
          <Box sx={{ flex: 1 }}>
            <Typography variant="body2" sx={{ fontWeight: 600 }}>
              {form.enabled ? "Active" : "Paused"}
            </Typography>
            <Typography
              variant="caption"
              component="div"
              sx={{ color: "text.secondary" }}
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
