"use client";

import AddOutlined from "@mui/icons-material/AddOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { PageHeader } from "@/ui-kit";
import { ConfirmDelete } from "@/ui-kit";
import { ScheduleDialog } from "@/components/ScheduleDialog";
import { SchedulesTable } from "@/components/SchedulesTable";
import { api, type ScheduleOut } from "@/lib/api";

export default function SchedulePage() {
  const { data, error } = useQuery({ queryKey: ["schedules"], queryFn: api.schedules, refetchInterval: 15_000 });
  // undefined: closed; null: new schedule; a schedule: edit it.
  const [editing, setEditing] = useState<ScheduleOut | null | undefined>(undefined);
  const [deleting, setDeleting] = useState<ScheduleOut | null>(null);
  const queryClient = useQueryClient();
  // The API replaces the whole schedule: send it back as it is, with only ``enabled`` changed.
  const toggle = useMutation({
    mutationFn: ({ s, enabled }: { s: ScheduleOut; enabled: boolean }) =>
      api.updateSchedule(s.id, { agent_id: s.agent_id, every_minutes: s.every_minutes, daily_at: s.daily_at, enabled }),
    meta: { success: (_data, v) => ((v as { enabled: boolean }).enabled ? "Schedule turned on" : "Schedule turned off") },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["schedules"] }),
  });

  return (
    <Stack spacing={2}>
      <PageHeader
        actions={
          <Button variant="contained" startIcon={<AddOutlined />} onClick={() => setEditing(null)}>
            New schedule
          </Button>
        }
      >
        Run an agent every few minutes or hours, or daily at a set time. It can work across every repository of the
        workspace, and each run shows up in Sessions.
      </PageHeader>
      {error && <Alert severity="error">{error.message}</Alert>}
      {data && (
        <SchedulesTable
          schedules={data}
          onEdit={setEditing}
          onDelete={setDeleting}
          onToggle={(s, enabled) => toggle.mutate({ s, enabled })}
          toggling={toggle.isPending ? toggle.variables.s.id : null}
        />
      )}
      {editing !== undefined && (
        <ScheduleDialog key={editing?.id ?? "new"} schedule={editing} onClose={() => setEditing(undefined)} />
      )}
      {deleting && (
        <ConfirmDelete
          title={`Delete the schedule of ${deleting.agent_name}?`}
          text="It stops running. Past sessions stay, and a run in progress is not stopped."
          onDelete={() => api.deleteSchedule(deleting.id)}
          invalidate={["schedules"]}
          onClose={() => setDeleting(null)}
        />
      )}
    </Stack>
  );
}
