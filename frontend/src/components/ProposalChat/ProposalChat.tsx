"use client";

import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import NextLink from "next/link";
import { useState } from "react";

import { MarkdownView } from "@/ui-kit";
import { api, type ProposalMessage, type ProposalOut } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import { sessionsUrl } from "@/lib/urls";

function Bubble({ message }: { message: ProposalMessage }) {
  const mine = message.role === "user";
  return (
    <Stack alignItems={mine ? "flex-end" : "flex-start"}>
      <Box
        sx={{
          maxWidth: "90%",
          px: 1.5,
          py: 1,
          borderRadius: 2,
          bgcolor: mine ? "primary.main" : "action.hover",
          color: mine ? "primary.contrastText" : "text.primary",
          whiteSpace: mine ? "pre-wrap" : undefined,
          fontSize: 14,
        }}
      >
        {mine ? message.text : <MarkdownView source={message.text} />}
      </Box>
      <Typography variant="caption" color="text.secondary" sx={{ mt: 0.25 }}>
        {mine ? "You" : message.role === "charles" ? "Charles" : "Agent"} · {relativeTime(message.at)}
      </Typography>
    </Stack>
  );
}

/**
 * A decision an agent left to you: why, the options it proposes (the recommended one marked, each with what it
 * means), the chat so far, and the answer box. Sending starts a session that acts on the answer; its reply comes
 * back here. ``header`` (title and link) is left out where the surrounding panel already shows them.
 */
export function ProposalChat({ proposal, header = true }: { proposal: ProposalOut; header?: boolean }) {
  const queryClient = useQueryClient();
  // A pick holds for the version of the proposal it was made on: when the agent asks again (new options),
  // it no longer counts and is not sent. The words stay.
  const [pick, setPick] = useState<{ number: number; version: string } | null>(null);
  const option = pick?.version === proposal.updated_at ? pick.number : null;
  const setOption = (number: number | null) => setPick(number === null ? null : { number, version: proposal.updated_at });
  const [text, setText] = useState("");
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["proposals"] });
    void queryClient.invalidateQueries({ queryKey: ["inbox"] });
  };
  const send = useMutation({
    mutationFn: () => api.answerProposal(proposal.id, { ...(option !== null && { option }), ...(text.trim() && { text: text.trim() }) }),
    onSuccess: () => {
      setOption(null);
      setText("");
      refresh();
    },
  });
  const dismiss = useMutation({ mutationFn: () => api.dismissProposal(proposal.id), onSuccess: refresh });
  const working = proposal.status === "answered";
  const error = send.error ?? dismiss.error;

  return (
    <Paper variant="outlined" sx={{ p: 1.5 }} aria-label={`Proposal: ${proposal.title}`} component="section">
      <Stack spacing={1.25}>
        {header && (
          <Stack direction="row" spacing={1} alignItems="center">
            <Typography variant="subtitle2" sx={{ flex: 1 }}>
              {proposal.title}
            </Typography>
            {proposal.url && (
              <Link href={proposal.url} target="_blank" rel="noopener noreferrer" variant="body2" underline="hover" sx={{ display: "inline-flex", alignItems: "center", gap: 0.5 }}>
                {proposal.kind !== "run" ? "Open thread" : "Open link"} <OpenInNewOutlined sx={{ fontSize: 14 }} />
              </Link>
            )}
          </Stack>
        )}
        <Typography variant="body2" color="text.secondary" sx={{ whiteSpace: "pre-wrap" }}>
          {proposal.reason}
        </Typography>

        <Stack spacing={0.75} role="radiogroup" aria-label="Options">
          {proposal.options.map((opt, index) => {
            const number = index + 1;
            const picked = option === number;
            return (
              <Button
                key={index}
                role="radio"
                aria-checked={picked}
                variant={picked ? "contained" : "outlined"}
                disabled={working}
                onClick={() => setOption(picked ? null : number)}
                sx={{ justifyContent: "flex-start", alignItems: "flex-start", textAlign: "left", textTransform: "none", gap: 1 }}
              >
                <Box component="span" sx={{ fontWeight: 600 }}>
                  {number}.
                </Box>
                <Box component="span" sx={{ flex: 1, display: "flex", flexDirection: "column" }}>
                  <span>{opt.label}</span>
                  {opt.detail && (
                    <Box component="span" sx={{ fontSize: 13, opacity: 0.8, whiteSpace: "pre-wrap" }}>
                      {opt.detail}
                    </Box>
                  )}
                </Box>
                {proposal.recommended === number && <Chip size="small" color="success" label="Recommended" />}
              </Button>
            );
          })}
        </Stack>

        {proposal.messages.length > 0 && (
          <Stack spacing={1} sx={{ pt: 0.5 }}>
            {proposal.messages.map((m, index) => (
              <Bubble key={index} message={m} />
            ))}
          </Stack>
        )}

        {working ? (
          <Stack direction="row" spacing={1} alignItems="center">
            <Chip size="small" color="info" label="An agent is working on your answer" />
            {proposal.run?.session_id && (
              <Button component={NextLink} href={sessionsUrl(proposal.run.session_id)} size="small">
                Open session
              </Button>
            )}
          </Stack>
        ) : (
          <>
            <TextField
              multiline
              minRows={2}
              size="small"
              label={option !== null ? `Option ${option}, and anything to add` : "Your answer or a question"}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
            <Stack direction="row" spacing={1}>
              <Button variant="contained" size="small" disabled={(option === null && !text.trim()) || send.isPending} onClick={() => send.mutate()}>
                Send
              </Button>
              <Box sx={{ flex: 1 }} />
              <Tooltip describeChild title="Done, handled elsewhere or no longer relevant: it leaves Your call">
                <Button size="small" color="inherit" disabled={dismiss.isPending} onClick={() => dismiss.mutate()}>
                  Mark resolved
                </Button>
              </Tooltip>
            </Stack>
          </>
        )}
        {error && <Alert severity="error">{error.message}</Alert>}
      </Stack>
    </Paper>
  );
}
