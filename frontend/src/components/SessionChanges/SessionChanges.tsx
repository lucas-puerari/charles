"use client";

import Refresh from "@mui/icons-material/Refresh";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, type FileChangeOut, type SessionOut } from "@/lib/api";
import { patchLines } from "@/lib/diff";
import { DiffStat, DiffView } from "@/ui-kit";

const MONO = "ui-monospace, SFMono-Regular, Menlo, monospace";

const STATUS: Record<FileChangeOut["status"], { label: string; color: "success" | "error" | "default" }> = {
  added: { label: "Added", color: "success" },
  modified: { label: "Modified", color: "default" },
  deleted: { label: "Deleted", color: "error" },
};

const BASE = {
  run: "Since the run started, commits included",
  head: "Uncommitted changes",
} as const;

/** One changed file, folded to its path and counts; its diff opens on request. */
function FileRow({ file }: { file: FileChangeOut }) {
  const status = STATUS[file.status];
  return (
    <Box
      component="details"
      sx={{
        border: 1,
        borderColor: "divider",
        borderRadius: 1.5,
        "& > summary": { cursor: "pointer", listStyle: "none", px: 1.5, py: 0.75 },
        "& > summary::-webkit-details-marker": { display: "none" },
      }}
    >
      <Stack
        component="summary"
        direction="row"
        spacing={1}
        sx={{ alignItems: "center", minWidth: 0 }}>
        <Chip size="small" variant="outlined" color={status.color} label={status.label} />
        <Typography variant="body2" noWrap sx={{ minWidth: 0, flex: 1, fontFamily: MONO, fontSize: 13 }}>
          {file.path}
        </Typography>
        {!file.binary && (
          <Typography variant="caption">
            <DiffStat added={file.added} removed={file.removed} />
          </Typography>
        )}
      </Stack>
      <Box sx={{ px: 1.5, pb: 1.25 }}>
        {file.patch !== null ? (
          <DiffView lines={patchLines(file.patch)} maxHeight={480} />
        ) : (
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            {file.binary ? "Binary file." : "Too large to show here: open it in your editor."}
          </Typography>
        )}
      </Box>
    </Box>
  );
}

/**
 * What a session changed in its folder, read with git when the tab opens and again when the session moves on
 * (never polled: git is not as cheap as the local database).
 */
export function SessionChanges({ session }: { session: Pick<SessionOut, "id" | "status" | "last_event_at"> }) {
  const changes = useQuery({
    queryKey: ["session-changes", session.id, session.status, session.last_event_at],
    queryFn: () => api.sessionChanges(session.id),
    refetchInterval: false,
    // Each session event makes a new key: keep the list (and the diffs opened in it) while it is read again.
    placeholderData: keepPreviousData,
  });
  if (changes.isPending) {
    return (
      <Stack
        role="status"
        aria-label="Reading the changes"
        sx={{ alignItems: "center", py: 4 }}>
        <CircularProgress size={24} />
      </Stack>
    );
  }
  if (changes.isError) return <Alert severity="error">{changes.error.message}</Alert>;
  const data = changes.data;
  if (!data.available) return <Alert severity="info">The changes cannot be read: {data.reason}</Alert>;
  const added = data.files.reduce((n, f) => n + f.added, 0);
  const removed = data.files.reduce((n, f) => n + f.removed, 0);
  return (
    <Stack spacing={1.5}>
      <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
        <Typography variant="body2" sx={{ fontWeight: 700 }}>
          {`${data.files.length} ${data.files.length === 1 ? "file" : "files"} changed`}
        </Typography>
        <Typography variant="body2">
          <DiffStat added={added} removed={removed} />
        </Typography>
        <Typography
          variant="caption"
          sx={{ color: "text.secondary", flex: 1 }}>
          {data.base && BASE[data.base]}
        </Typography>
        <Tooltip title="Read the changes again">
          <span>
            <IconButton size="small" aria-label="Read the changes again" onClick={() => void changes.refetch()} disabled={changes.isFetching}>
              <Refresh fontSize="small" />
            </IconButton>
          </span>
        </Tooltip>
      </Stack>
      {data.truncated && <Alert severity="warning">More files changed than shown here: see them in your editor.</Alert>}
      {data.files.length === 0 && (
        <Typography variant="body2" sx={{ color: "text.secondary" }}>
          Nothing changed.
        </Typography>
      )}
      {data.files.map((f) => (
        <FileRow key={f.path} file={f} />
      ))}
    </Stack>
  );
}
