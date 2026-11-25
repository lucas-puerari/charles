"use client";

import CodeOutlined from "@mui/icons-material/CodeOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { EDITOR_KEY } from "@/components/LocalPath";
import { api, type EditorStatus } from "@/lib/api";
import { Code, Requirement, SettingsCard, readiness } from "@/ui-kit";

const NONE = "none";

/** The code editor local folders open in: projects, worktrees and workspace folders become links to it. */
export function EditorSettings() {
  const queryClient = useQueryClient();
  const { data, error, refetch, isFetching } = useQuery({ queryKey: EDITOR_KEY, queryFn: api.editor });
  const save = useMutation({
    mutationFn: api.setEditor,
    meta: {
      success: (out) => {
        const status = out as EditorStatus;
        const picked = status.editors.find((e) => e.key === status.selected);
        return picked ? `Folders open in ${picked.name}` : "Folders no longer open in an editor";
      },
    },
    onSuccess: (status) => queryClient.setQueryData(EDITOR_KEY, status),
  });
  if (error) return <Alert severity="error">{error.message}</Alert>;
  if (!data) return null;
  return (
    <SettingsCard
      icon={<CodeOutlined />}
      title="Editor"
      status={data.selected === null ? { label: "Off", tone: "default" } : readiness(data.ready)}
      description="Click a project, a worktree or a workspace folder in the console to open it in this editor."
      footerEnd={<Button size="small" disabled={isFetching} onClick={() => void refetch()}>Check again</Button>}
      checks={
        <>
          {data.editors.map((e) => (
            <Requirement key={e.key} ok={e.installed}>
              {e.installed
                ? <>{e.name}: <Code>{e.path}</Code></>
                : <>{e.name} not found: install it, or put <Code>{e.cli}</Code> on the PATH</>}
            </Requirement>
          ))}
        </>
      }
    >
      <TextField
        select
        size="small"
        fullWidth
        label="Open folders in"
        value={data.selected ?? NONE}
        disabled={save.isPending}
        onChange={(e) => save.mutate(e.target.value === NONE ? null : e.target.value)}
        sx={{ mt: 1 }}
      >
        <MenuItem value={NONE}>None</MenuItem>
        {data.editors.map((e) => (
          <MenuItem key={e.key} value={e.key} disabled={!e.installed && e.key !== data.selected}>
            {e.installed ? e.name : `${e.name} (not installed)`}
          </MenuItem>
        ))}
      </TextField>
    </SettingsCard>
  );
}
