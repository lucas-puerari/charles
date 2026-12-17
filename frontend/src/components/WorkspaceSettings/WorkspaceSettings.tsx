"use client";

import ArrowUpward from "@mui/icons-material/ArrowUpward";
import Close from "@mui/icons-material/Close";
import FolderOutlined from "@mui/icons-material/FolderOutlined";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import IconButton from "@mui/material/IconButton";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { LocalPath } from "@/components/LocalPath";
import { api } from "@/lib/api";

import { entryPointState } from "@/lib/setup";
import { CardSection, Code, Requirement, SettingsCard, stateStatus } from "@/ui-kit";

/** Browse folders inside the home and pick one. */
export function FolderPicker({
  onPick,
  onClose,
}: {
  onPick: (path: string) => void;
  onClose: () => void;
}) {
  const [path, setPath] = useState("~");
  const listing = useQuery({
    queryKey: ["browse", path],
    queryFn: () => api.browse(path),
  });
  const current = listing.data;

  return (
    <Dialog open onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Choose a workspace folder</DialogTitle>
      <DialogContent>
        {listing.error && (
          <Alert severity="error">{listing.error.message}</Alert>
        )}
        <Stack
          direction="row"
          spacing={1}
          sx={{ alignItems: "center", mb: 1 }}>
          <IconButton
            size="small"
            aria-label="Parent folder"
            disabled={!current?.parent}
            onClick={() => current?.parent && setPath(current.parent)}
          >
            <ArrowUpward fontSize="small" />
          </IconButton>
          <Typography
            variant="body2"
            sx={{ fontFamily: "monospace", wordBreak: "break-all" }}
          >
            {current?.path ?? path}
          </Typography>
        </Stack>
        <Paper variant="outlined" sx={{ maxHeight: 320, overflow: "auto" }}>
          <List dense disablePadding>
            {(current?.dirs ?? []).map((d) => (
              <ListItemButton
                key={d}
                onClick={() => current && setPath(`${current.path}/${d}`)}
              >
                <ListItemIcon sx={{ minWidth: 32 }}>
                  <FolderOutlined fontSize="small" />
                </ListItemIcon>
                <ListItemText primary={d} />
              </ListItemButton>
            ))}
            {current?.dirs.length === 0 && (
              <Typography
                variant="body2"
                sx={{ color: "text.secondary", p: 2 }}>
                No sub-folders.
              </Typography>
            )}
          </List>
        </Paper>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button
          variant="contained"
          disabled={!current}
          onClick={() => current && onPick(current.path)}
        >
          Use this folder
        </Button>
      </DialogActions>
    </Dialog>
  );
}

/** Settings card: the folders where sessions may be started (the workspace entry point). */
export function WorkspaceSettings() {
  const queryClient = useQueryClient();
  const ws = useQuery({ queryKey: ["workspace"], queryFn: api.workspace });
  const [picking, setPicking] = useState(false);
  const save = useMutation({
    mutationFn: api.setWorkspace,
    meta: { success: "Workspace saved" },
    onSuccess: (data) => queryClient.setQueryData(["workspace"], data),
  });
  const folders = ws.data?.folders ?? [];
  const repos = ws.data?.repos ?? [];
  const ready = ws.data ? entryPointState(ws.data) === "ready" : false;
  const countIn = (folder: string) => repos.filter((r) => r.path.startsWith(`${folder}/`)).length;
  const error = ws.error;

  return (
    <SettingsCard
      id="entry-point"
      icon={<FolderOutlined />}
      title="Entry point"
      subtitle="where sessions run"
      status={stateStatus(ready ? "ready" : "missing")}
      description="Charles finds the git repositories inside these folders and starts each session in a worktree of the right one. Sessions never run outside them."
      checks={
        ws.data && (
          <Requirement ok={ready}>
            {ready
              ? `${repos.length} repositories in ${folders.length} ${folders.length === 1 ? "folder" : "folders"}`
              : "Add at least one folder: sessions cannot be started until then"}
          </Requirement>
        )
      }
      footerEnd={
        <Button size="small" onClick={() => setPicking(true)}>
          Add folder
        </Button>
      }
    >
      {ready && (
        <CardSection title="Folders">
          {folders.map((f) => (
            <Stack key={f} direction="row" spacing={1} sx={{ alignItems: "center" }}>
              <FolderOutlined fontSize="small" color="action" />
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Box sx={{ wordBreak: "break-all" }}>
                  <Code>
                    <LocalPath path={f}>{f}</LocalPath>
                  </Code>
                </Box>
                <Typography
                  variant="caption"
                  sx={{ color: "text.secondary", display: "block" }}>
                  {countIn(f)} repositories
                </Typography>
              </Box>
              <IconButton size="small" aria-label={`Remove ${f}`} onClick={() => save.mutate(folders.filter((x) => x !== f))}>
                <Close fontSize="small" />
              </IconButton>
            </Stack>
          ))}
        </CardSection>
      )}
      {error && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {error.message}
        </Alert>
      )}
      {picking && (
        <FolderPicker
          onClose={() => setPicking(false)}
          onPick={(path) => {
            setPicking(false);
            save.mutate([...folders, path]);
          }}
        />
      )}
    </SettingsCard>
  );
}
