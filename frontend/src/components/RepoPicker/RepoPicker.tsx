"use client";

import Alert from "@mui/material/Alert";
import Autocomplete from "@mui/material/Autocomplete";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useQuery } from "@tanstack/react-query";
import NextLink from "next/link";

import { api } from "@/lib/api";
import { ENTRY_POINT_URL } from "@/lib/setup";

/** A repository of the workspace; asks for workspace folders first when there are none. */
export function RepoPicker({
  value,
  onChange,
  helperText,
  onLeave,
}: {
  value: string;
  onChange: (path: string) => void;
  helperText: string;
  onLeave?: () => void;
}) {
  const ws = useQuery({ queryKey: ["workspace"], queryFn: api.workspace });
  const repos = ws.data?.repos ?? [];
  if (ws.data?.folders.length === 0) {
    return (
      <Alert
        severity="warning"
        action={
          <Button component={NextLink} href={ENTRY_POINT_URL} size="small" onClick={onLeave}>
            Set up
          </Button>
        }
      >
        Choose your workspace folders first: sessions only run inside them.
      </Alert>
    );
  }
  return (
    <Autocomplete
      options={repos}
      value={repos.find((r) => r.path === value) ?? null}
      getOptionLabel={(r) => r.path}
      isOptionEqualToValue={(a, b) => a.path === b.path}
      groupBy={(r) => (r.worktree ? "Worktrees" : "Repositories")}
      onChange={(_e, r) => onChange(r?.path ?? "")}
      renderOption={(props, r) => (
        <li {...props} key={r.path}>
          <Stack sx={{ minWidth: 0 }}>
            <Typography variant="body2" noWrap>
              {r.name}
            </Typography>
            <Typography variant="caption" noWrap sx={{ color: "text.secondary" }}>
              {r.remote ?? r.path}
            </Typography>
          </Stack>
        </li>
      )}
      renderInput={(params) => <TextField {...params} label="Repository" required helperText={helperText} />}
    />
  );
}
