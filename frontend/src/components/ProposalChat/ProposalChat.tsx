"use client";

import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import NextLink from "next/link";
import { useState } from "react";

import { ChatBubble } from "@/components/ChatBubble";
import { api, type ProposalOut } from "@/lib/api";
import { sessionsUrl } from "@/lib/urls";
import { MarkdownView, MessageComposer } from "@/ui-kit";

/**
 * A decision an agent left to you: why, the options it proposes (the recommended one marked, each with what it
 * means), the chat so far, and the answer box. Sending starts a session that acts on the answer; its reply comes
 * back here. Declining closes it with none of the options: no session starts, the words written (if any) go
 * into its chat as why. ``header`` (title and link) is left out where the surrounding panel already shows them;
 * ``onAnswered`` runs once the answer is sent or the decision declined (a panel that holds only it closes).
 */
export function ProposalChat({
  proposal,
  header = true,
  onAnswered,
}: {
  proposal: ProposalOut;
  header?: boolean;
  onAnswered?: () => void;
}) {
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
    meta: { success: "Answer sent" },
    onSuccess: () => {
      setOption(null);
      setText("");
      refresh();
      onAnswered?.();
    },
  });
  const decline = useMutation({
    mutationFn: () => api.dismissProposal(proposal.id, text.trim() || undefined),
    meta: { success: "Declined" },
    onSuccess: () => {
      setOption(null);
      setText("");
      refresh();
      onAnswered?.();
    },
  });
  const working = proposal.status === "answered";

  return (
    <Paper
      variant="outlined"
      // Inside a panel that already shows title and link, it is the panel's body: no second frame.
      sx={header ? { p: 1.5 } : { p: 0, border: 0, bgcolor: "transparent" }}
      aria-label={`Proposal: ${proposal.title}`} component="section">
      <Stack spacing={1.25}>
        {header && (
          <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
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
        {/* Agents write the reason in markdown: links to threads, quoted prompt text in code blocks. */}
        <Box sx={{ color: "text.secondary" }}>
          <MarkdownView source={proposal.reason} />
        </Box>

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
                <Box component="span" sx={{ fontWeight: 600, minWidth: "1.25em", fontVariantNumeric: "tabular-nums" }}>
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
          <Stack spacing={1} sx={{ pt: 0.5 }} role="log" aria-label="Chat with the agent">
            {proposal.messages.map((m, index) => (
              <ChatBubble key={index} role={m.role} text={m.text} at={m.at} />
            ))}
          </Stack>
        )}

        {working ? (
          <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
            <Chip size="small" color="info" label="An agent is working on your answer" />
            {proposal.run?.session_id && (
              <Button component={NextLink} href={sessionsUrl(proposal.run.session_id)} size="small">
                Open session
              </Button>
            )}
          </Stack>
        ) : (
          <Stack spacing={0.75}>
            <MessageComposer
              label={option !== null ? `Option ${option}, and anything to add` : "Your answer or a question"}
              value={text}
              onChange={setText}
              onSend={() => send.mutate()}
              canSend={option !== null || text.trim() !== ""}
              sending={send.isPending}
              disabled={decline.isPending}
            />
            <Box>
              <Tooltip describeChild title="None of these: close it without starting a session. What you wrote goes into the chat as why.">
                <Button size="small" color="inherit" loading={decline.isPending} disabled={send.isPending} onClick={() => decline.mutate()}>
                  Decline
                </Button>
              </Tooltip>
            </Box>
          </Stack>
        )}
      </Stack>
    </Paper>
  );
}
