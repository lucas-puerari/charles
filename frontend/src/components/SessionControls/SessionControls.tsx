"use client";

import LockOutlined from "@mui/icons-material/LockOutlined";
import SendOutlined from "@mui/icons-material/SendOutlined";
import StopCircleOutlined from "@mui/icons-material/StopCircleOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, type SessionOut } from "@/lib/api";
import { Code, ConfirmDialog } from "@/ui-kit";

/** A running session the console cannot type into: it runs in a terminal Charles does not own. */
export const isReadOnly = (s: Pick<SessionOut, "activity" | "controllable">) => s.activity === "online" && !s.controllable;

const READ_ONLY_HINT = "Read-only: it runs in a terminal Charles cannot type into. Answer it there.";

/** "Read-only" on a running session the console can only watch; nothing for the others. */
export function ReadOnlyChip({ session, compact = false }: { session: Pick<SessionOut, "activity" | "controllable">; compact?: boolean }) {
  if (!isReadOnly(session)) return null;
  return (
    <Tooltip title={READ_ONLY_HINT}>
      <Chip
        size="small"
        variant="outlined"
        color="warning"
        icon={<LockOutlined />}
        label={compact ? undefined : "Read-only"}
        aria-label="Read-only"
        sx={compact ? { "& .MuiChip-label": { display: "none" }, "& .MuiChip-icon": { mx: 0.5 } } : undefined}
      />
    </Tooltip>
  );
}

/** Why a running session is read-only, and how to make the next ones answerable from here. */
export function ReadOnlyNotice({ session }: { session: Pick<SessionOut, "activity" | "controllable" | "cli"> }) {
  if (!isReadOnly(session)) return null;
  return (
    <Alert severity="info" icon={<LockOutlined fontSize="inherit" />}>
      This session is read-only: it runs in a terminal Charles cannot type into, so answer it there. Start sessions
      with <Code>charles run {session.cli}</Code> to answer them from here; Charles&apos; terminal needs tmux
      (<Link href="/settings">Settings, System</Link>).
    </Alert>
  );
}

/** What went wrong typing into a session: the platform's reason (read-only, working, someone typing). */
export function SendError({ error }: { error: Error | null }) {
  return error ? <Alert severity="warning">{error.message}</Alert> : null;
}

/** Send a message to a session in Charles' terminal; held while its agent works. */
export function SessionComposer({ session }: { session: Pick<SessionOut, "id" | "status" | "controllable"> }) {
  const [text, setText] = useState("");
  const queryClient = useQueryClient();
  const send = useMutation({
    mutationFn: (message: string) => api.sendSessionInput(session.id, { text: message }),
    onSuccess: () => {
      setText("");
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  if (!session.controllable) return null;
  const working = session.status === "running";
  const submit = () => text.trim() && !working && send.mutate(text);
  return (
    <Stack spacing={1} role="form" aria-label="Message the session">
      <SendError error={send.error} />
      <Stack direction="row" spacing={1} alignItems="flex-end">
        <TextField
          multiline
          maxRows={8}
          fullWidth
          size="small"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={working ? "The agent is working: write once it stops or asks you" : "Message the session (Cmd/Ctrl+Enter sends)"}
          label="Message"
        />
        <Button
          variant="contained"
          endIcon={<SendOutlined />}
          disabled={!text.trim() || working || send.isPending}
          onClick={submit}
        >
          Send
        </Button>
      </Stack>
    </Stack>
  );
}

/** Pick an option of what the session asks, by its number (its CLI picks it on that key). */
export function useChoose(sessionId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (choice: number) => api.sendSessionInput(sessionId, { choice }),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["sessions"] }),
  });
}

/** End a session in Charles' terminal (its CLI exits; a run in it ends), after a confirmation. */
export function EndSessionButton({ session }: { session: Pick<SessionOut, "id" | "controllable"> }) {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const end = useMutation({
    mutationFn: () => api.closeSession(session.id),
    onSuccess: () => {
      setOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  if (!session.controllable) return null;
  return (
    <>
      <Button size="small" color="error" startIcon={<StopCircleOutlined />} onClick={() => setOpen(true)}>
        End session
      </Button>
      <ConfirmDialog
        open={open}
        title="End this session?"
        confirmLabel="End session"
        color="error"
        busy={end.isPending}
        error={end.error}
        onConfirm={() => end.mutate()}
        onClose={() => setOpen(false)}
      >
        Its CLI exits; a run in it ends with it. You can resume it later from its resume command.
      </ConfirmDialog>
    </>
  );
}


/**
 * What a session in Charles' terminal asks while it waits, read from its screen (its CLI writes the question to its
 * transcript only once answered), with a button per numbered option: the click presses that number.
 */
export function ScreenPrompt({ session }: { session: Pick<SessionOut, "id" | "status" | "controllable"> }) {
  const waiting = session.controllable && session.status === "waiting";
  const screen = useQuery({
    queryKey: ["session-screen", session.id],
    queryFn: () => api.sessionScreen(session.id),
    enabled: waiting,
    refetchInterval: waiting ? 2000 : false,
  });
  const choose = useChoose(session.id);
  if (!waiting) return null;
  return (
    <Stack
      role="region"
      aria-label="Waiting for your answer"
      spacing={1.25}
      sx={{ border: 1, borderColor: "warning.main", borderRadius: 1, px: 1.5, py: 1.25 }}
    >
      <Typography variant="caption" fontWeight={700} color="warning.main">
        Waiting for your answer
      </Typography>
      {screen.error && <Alert severity="warning">{screen.error.message}</Alert>}
      {screen.data && (
        <Box
          component="pre"
          aria-label="The session's terminal"
          sx={{
            m: 0, p: 1, borderRadius: 1, bgcolor: "action.hover", fontSize: 12, overflowX: "auto",
            fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", maxHeight: 280, overflowY: "auto",
          }}
        >
          {screen.data.text}
        </Box>
      )}
      {screen.data && screen.data.options.length > 0 && (
        <Stack spacing={0.75}>
          {screen.data.options.map((o) => (
            <Button
              key={o.number}
              variant="outlined"
              size="small"
              disabled={choose.isPending}
              onClick={() => choose.mutate(o.number)}
              sx={{ justifyContent: "flex-start", textAlign: "left", textTransform: "none" }}
            >
              <Box component="span">
                <Box component="span" fontWeight={600}>{`${o.number}. ${o.label}`}</Box>
                {o.detail && <Box component="span" sx={{ color: "text.secondary" }}>{`: ${o.detail}`}</Box>}
              </Box>
            </Button>
          ))}
        </Stack>
      )}
      <SendError error={choose.error} />
      <Typography variant="caption" color="text.secondary">
        Pick an option, or write your answer below.
      </Typography>
    </Stack>
  );
}
