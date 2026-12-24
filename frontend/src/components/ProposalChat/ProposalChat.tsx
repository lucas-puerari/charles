"use client";

import BlockOutlined from "@mui/icons-material/BlockOutlined";
import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import Alert from "@mui/material/Alert";
import AlertTitle from "@mui/material/AlertTitle";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import NextLink from "next/link";
import { useEffect, useRef, useState } from "react";

import { ChatBubble } from "@/components/ChatBubble";
import { api, type ProposalOut } from "@/lib/api";
import { sessionsUrl } from "@/lib/urls";
import { MessageComposer } from "@/ui-kit";

import { waitingOn } from "./state";

/**
 * A decision an agent left to you, read as a chat: why (the agent's first message) and the replies so far, then
 * the options it proposes (the recommended one marked, each with what it means) and Decline, right above the
 * answer box. Sending starts a session that acts on the answer; its reply comes back here. Sending with Decline
 * picked closes it with none of the options: no session starts, the words written (if any) go into its chat as why. ``header`` (title and link)
 * is left out where the surrounding panel already shows them; there the answer box sticks to the panel's bottom.
 * ``onAnswered`` runs once the answer is sent or the decision declined (a panel that holds only it closes).
 * A session stopped by its CLI's usage limit stands out in the chat; while it is the last word, a warning above the
 * answer box says the answer was not acted on and what to do.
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
  const [pick, setPick] = useState<{ choice: Choice; version: string } | null>(null);
  const choice = pick?.version === proposal.updated_at ? pick.choice : null;
  const option = typeof choice === "number" ? choice : null;
  const declining = choice === "decline";
  const setChoice = (next: Choice | null) => setPick(next === null ? null : { choice: next, version: proposal.updated_at });
  const [text, setText] = useState("");
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["proposals"] });
    void queryClient.invalidateQueries({ queryKey: ["inbox"] });
  };
  const send = useMutation({
    mutationFn: () => api.answerProposal(proposal.id, { ...(option !== null && { option }), ...(text.trim() && { text: text.trim() }) }),
    meta: { success: "Answer sent" },
    onSuccess: () => {
      setChoice(null);
      setText("");
      refresh();
      onAnswered?.();
    },
  });
  const decline = useMutation({
    mutationFn: () => api.dismissProposal(proposal.id, text.trim() || undefined),
    meta: { success: "Declined" },
    onSuccess: () => {
      setChoice(null);
      setText("");
      refresh();
      onAnswered?.();
    },
  });
  const working = proposal.status === "answered";
  // Waiting on someone else: the options were answered already; you may still write (a version out, a new plan).
  const on = waitingOn(proposal);
  const limited = !working && proposal.messages.at(-1)?.usage_limit === true;
  // In a panel, a long chat would push the options out of sight: open on them, the chat above.
  const optionsRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!header) optionsRef.current?.scrollIntoView({ block: "nearest" });
  }, [header, proposal.id]);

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
        {/* The agent's question opens the chat, the replies follow in order. The reason is markdown: links to
            threads, quoted prompt text in code blocks. */}
        <Stack spacing={1} role="log" aria-label="Chat with the agent">
          <ChatBubble role="agent" text={proposal.reason} at={proposal.created_at} />
          {proposal.messages.map((m, index) =>
            m.usage_limit ? (
              <Alert key={index} severity="warning" role="note" aria-label="Usage limit reached" sx={{ fontSize: 14, overflowWrap: "anywhere" }}>
                <AlertTitle sx={{ fontSize: 14 }}>Usage limit reached</AlertTitle>
                {m.text}
              </Alert>
            ) : (
              <ChatBubble key={index} role={m.role} text={m.text} at={m.at} />
            ),
          )}
        </Stack>

        {/* The options come last, next to the answer box: they are what you answer with, as of the last reply. */}
        <Stack spacing={0.75} role="radiogroup" aria-label="Options" ref={optionsRef} sx={{ scrollMarginBottom: 120 }}>
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            {working || on ? "The options" : "Pick one, or write your own answer"}
          </Typography>
          {proposal.options.map((opt, index) => {
            const number = index + 1;
            const picked = option === number;
            return (
              <Button
                key={index}
                role="radio"
                aria-checked={picked}
                variant="outlined"
                color={picked ? "primary" : "inherit"}
                disabled={working || on !== null}
                onClick={() => setChoice(picked ? null : number)}
                sx={choiceSx(picked)}
              >
                <Box component="span" sx={{ fontWeight: 600, minWidth: "1.25em", fontVariantNumeric: "tabular-nums", color: picked ? "primary.main" : "text.secondary" }}>
                  {number}.
                </Box>
                <Box component="span" sx={{ flex: 1, display: "flex", flexDirection: "column", gap: 0.25 }}>
                  <Box component="span" sx={{ fontWeight: 600 }}>
                    {opt.label}
                  </Box>
                  {opt.detail && (
                    <Box component="span" sx={{ fontSize: 13, fontWeight: 400, color: "text.secondary", whiteSpace: "pre-wrap" }}>
                      {opt.detail}
                    </Box>
                  )}
                </Box>
                {proposal.recommended === number && <Chip size="small" color="success" variant="outlined" label="Recommended" />}
              </Button>
            );
          })}
          {/* Declining is one more choice, not a button next to Send: picked, Send closes it without a session. */}
          {!working && (
            <Button role="radio" aria-checked={declining} variant="outlined" color={declining ? "primary" : "inherit"} onClick={() => setChoice(declining ? null : "decline")} sx={choiceSx(declining)}>
              <Box component="span" sx={{ minWidth: "1.25em", display: "inline-flex", pt: 0.25, color: declining ? "primary.main" : "text.secondary" }}>
                <BlockOutlined sx={{ fontSize: 16 }} />
              </Box>
              <Box component="span" sx={{ flex: 1, display: "flex", flexDirection: "column", gap: 0.25 }}>
                <Box component="span" sx={{ fontWeight: 600 }}>
                  Decline
                </Box>
                <Box component="span" sx={{ fontSize: 13, fontWeight: 400, color: "text.secondary" }}>
                  None of these: close it without starting a session. What you write goes into the chat as why.
                </Box>
              </Box>
            </Button>
          )}
        </Stack>
      </Stack>
      <Box
        aria-label="Your answer"
        role="group"
        // In a panel the answer box stays in view under a long chat: it sticks to the bottom of the scrolling body.
        sx={header ? { mt: 1.25 } : { position: "sticky", bottom: "-16px", mt: 1.25, mx: -2.5, mb: -2, px: 2.5, py: 1.5, bgcolor: "background.paper", borderTop: 1, borderColor: "divider", zIndex: 1 }}
      >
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
          <Stack spacing={1}>
            {on && (
              <Alert severity="info" role="status" aria-label="Waiting on others">
                Nothing to decide: waiting on {on}. Write only to add something (a version published, a change of plan): an agent picks it up.
              </Alert>
            )}
            {limited && (
              <Alert severity="warning" role="status">
                Your answer was not acted on: the agent&apos;s CLI hit its usage limit. Send it again once the limit resets, or move the agent to another CLI in{" "}
                <Link component={NextLink} href={proposal.run?.agent_id ? `/agents?agent=${proposal.run.agent_id}` : "/agents"}>
                  Agents
                </Link>
                : the answer then starts a new session there.
              </Alert>
            )}
            <MessageComposer
              label={declining ? "Why you decline (optional)" : option !== null ? `Option ${option}, and anything to add` : "Your answer or a question"}
              value={text}
              onChange={setText}
              onSend={() => (declining ? decline.mutate() : send.mutate())}
              canSend={choice !== null || text.trim() !== ""}
              sending={send.isPending || decline.isPending}
            />
          </Stack>
        )}
      </Box>
    </Paper>
  );
}

/** What can be picked: one of the agent's options (its number, from 1) or none of them. */
type Choice = number | "decline";

/** An option to pick, Decline included. Neutral until picked: the options are a choice, not calls to action next to Send. */
function choiceSx(picked: boolean) {
  return {
    justifyContent: "flex-start",
    alignItems: "flex-start",
    textAlign: "left",
    textTransform: "none",
    gap: 1,
    px: 1.5,
    color: "text.primary",
    borderColor: picked ? "primary.main" : "divider",
    bgcolor: picked ? "action.selected" : undefined,
    "&:hover": { borderColor: picked ? "primary.main" : "text.secondary" },
  } as const;
}
