"use client";

import PlayArrowOutlined from "@mui/icons-material/PlayArrowOutlined";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, type ScheduleOut } from "@/lib/api";

/** Why a schedule cannot be run now, or null: one run at a time, as when it fires by itself. */
function blocked(s: ScheduleOut): string | null {
  const status = s.last_run?.status;
  return status === "queued" || status === "running" ? "A run of it is still going" : null;
}

/**
 * Run a schedule now, paused or not, without moving its next time: an icon in a table row, a button in its panel.
 * It runs the saved schedule; the run shows up in Sessions.
 */
export function RunScheduleButton({ schedule, variant = "icon" }: { schedule: ScheduleOut; variant?: "icon" | "button" }) {
  const queryClient = useQueryClient();
  const run = useMutation({
    mutationFn: () => api.runSchedule(schedule.id),
    meta: { success: `Run of ${schedule.agent_name} queued: it shows up in Sessions` },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["schedules"] });
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const why = blocked(schedule);
  const label = `Run ${schedule.agent_name} now`;
  if (variant === "button") {
    return (
      <Tooltip title={why ?? "Runs the saved schedule now; its next time stays"}>
        <span>
          <Button
            startIcon={<PlayArrowOutlined />}
            loading={run.isPending}
            disabled={why !== null}
            onClick={() => run.mutate()}
          >
            Run now
          </Button>
        </span>
      </Tooltip>
    );
  }
  return (
    <Tooltip title={why ?? "Run now"}>
      <span>
        <IconButton size="small" aria-label={label} loading={run.isPending} disabled={why !== null} onClick={() => run.mutate()}>
          <PlayArrowOutlined fontSize="small" />
        </IconButton>
      </span>
    </Tooltip>
  );
}
