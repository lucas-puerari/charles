"use client";

import StopCircleOutlined from "@mui/icons-material/StopCircleOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import Stack from "@mui/material/Stack";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, type SessionOut } from "@/lib/api";
import { ConfirmDialog, MessageComposer } from "@/ui-kit";

/** Send a message to a session in Charles' terminal; held while its agent works. Mount it only on a controllable one. */
export function SessionComposer({ session }: { session: Pick<SessionOut, "id" | "status"> }) {
  const [text, setText] = useState("");
  const queryClient = useQueryClient();
  const send = useMutation({
    mutationFn: (message: string) => api.sendSessionInput(session.id, { text: message }),
    onSuccess: () => {
      setText("");
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const working = session.status === "running";
  return (
    <MessageComposer
      label="Message"
      placeholder={working ? "The agent is working: write once it stops or asks you" : "Message the session"}
      value={text}
      onChange={setText}
      onSend={() => send.mutate(text)}
      canSend={!working && text.trim() !== ""}
      sending={send.isPending}
    />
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

/** End a session in Charles' terminal (its CLI exits; a run in it ends), after a confirmation; `onEnded` once it has. */
export function EndSessionButton({
  session,
  onEnded,
}: {
  session: Pick<SessionOut, "id" | "controllable">;
  onEnded?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const end = useMutation({
    mutationFn: () => api.closeSession(session.id),
    meta: { success: "Session ended" },
    onSuccess: () => {
      setOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      onEnded?.();
    },
  });
  if (!session.controllable) return null;
  return (
    <>
      <Tooltip title="End session">
        <IconButton size="small" color="error" aria-label="End session" onClick={() => setOpen(true)}>
          <StopCircleOutlined fontSize="small" />
        </IconButton>
      </Tooltip>
      <ConfirmDialog
        open={open}
        title="End this session?"
        confirmLabel="End session"
        color="error"
        busy={end.isPending}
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
      <Typography
        variant="caption"
        sx={{ fontWeight: 700, color: "warning.main" }}>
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
                <Box component="span" sx={{ fontWeight: 600 }}>{`${o.number}. ${o.label}`}</Box>
                {o.detail && <Box component="span" sx={{ color: "text.secondary" }}>{`: ${o.detail}`}</Box>}
              </Box>
            </Button>
          ))}
        </Stack>
      )}
      <Typography variant="caption" sx={{ color: "text.secondary" }}>
        Pick an option, or write your answer below.
      </Typography>
    </Stack>
  );
}
