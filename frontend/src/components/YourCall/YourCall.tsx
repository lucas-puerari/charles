"use client";

import DoneOutlined from "@mui/icons-material/DoneOutlined";
import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import TerminalOutlined from "@mui/icons-material/TerminalOutlined";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import NextLink from "next/link";
import { Fragment, useState, type ReactNode } from "react";

import { CardSection, Section, SidePanel } from "@/ui-kit";
import { api, type ItemOut, type ProposalOut, type SessionOut } from "@/lib/api";
import { modelName, relativeTime, sessionName, shortPath } from "@/lib/format";
import { groupByMr, refOf, shortRef } from "@/lib/items";
import { sessionsUrl } from "@/lib/urls";

import { BrandIcon } from "@/components/BrandIcon";
import { ConversationDrawer } from "@/components/Conversation";
import { displayTitle } from "@/components/InboxRow";
import { ProposalChat } from "@/components/ProposalChat";

function SourceIcon({ proposal }: { proposal: ProposalOut }) {
  return (
    <Tooltip title={proposal.source_name ?? "Charles run"}>
      <Box sx={{ display: "flex", color: "text.secondary" }}>
        {proposal.brand ? <BrandIcon kind={proposal.brand} size={16} /> : <SmartToyOutlined sx={{ fontSize: 16 }} />}
      </Box>
    </Tooltip>
  );
}

/**
 * Where a decision comes from, each part a way to it: the inbox item (opens its details), the thread or page,
 * the session of the run that asked or is answering, the project, and when it last changed.
 */
function References({ proposal, item, onOpenItem }: { proposal: ProposalOut; item?: ItemOut; onOpenItem: (item: ItemOut) => void }) {
  const parts: { key: string; node: ReactNode }[] = [];
  if (proposal.project) parts.push({ key: "project", node: proposal.project });
  if (item) {
    const ref = shortRef(item);
    parts.push({
      key: "item",
      node: (
        <Link component="button" type="button" underline="hover" onClick={() => onOpenItem(item)} sx={{ verticalAlign: "baseline", fontSize: "inherit", maxWidth: 360, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {[ref, displayTitle(item)].filter(Boolean).join(" ")}
        </Link>
      ),
    });
  } else if (proposal.kind !== "run") {
    parts.push({ key: "item", node: `${proposal.ref} (not in the inbox)` });
  } else if (proposal.ref.startsWith("run-")) {
    parts.push({ key: "item", node: "from a run, no inbox item" });
  } else {
    parts.push({ key: "item", node: "its item left the inbox" });
  }
  if (proposal.url) {
    parts.push({
      key: "url",
      node: (
        <Link href={proposal.url} target="_blank" rel="noopener noreferrer" underline="hover" sx={{ display: "inline-flex", alignItems: "center", gap: 0.25 }}>
          {proposal.kind !== "run" ? "Thread" : "Link"} <OpenInNewOutlined sx={{ fontSize: 12 }} />
        </Link>
      ),
    });
  }
  if (proposal.run?.session_id) {
    parts.push({
      key: "session",
      node: (
        <Link component={NextLink} href={sessionsUrl(proposal.run.session_id)} underline="hover">
          Session
        </Link>
      ),
    });
  }
  parts.push({ key: "time", node: relativeTime(proposal.updated_at) });
  return (
    <Typography variant="caption" color="text.secondary" component="div" sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", columnGap: 0.75 }} aria-label="References">
      {parts.map((p, i) => (
        <Fragment key={p.key}>
          {i > 0 && <span aria-hidden>·</span>}
          <span>{p.node}</span>
        </Fragment>
      ))}
    </Typography>
  );
}

/** A decision in the side panel every detail view uses: its references, why, the options and the chat. */
function YourCallDetail({ proposal, item, onOpenItem, onClose }: { proposal: ProposalOut; item?: ItemOut; onOpenItem: (item: ItemOut) => void; onClose: () => void }) {
  return (
    <SidePanel
      label="Proposal details"
      closeLabel="Close details"
      onClose={onClose}
      icon={<SourceIcon proposal={proposal} />}
      overline="Your call"
      title={proposal.title}
      chips={<References proposal={proposal} item={item} onOpenItem={onOpenItem} />}
    >
      <CardSection title="Decide">
        <ProposalChat proposal={proposal} header={false} />
      </CardSection>
    </SidePanel>
  );
}

type Call = { kind: "proposal"; proposal: ProposalOut; waiting: boolean; at: string } | { kind: "session"; session: SessionOut; waiting: true; at: string };

/** A session stopped on a permission or a question: open its conversation to answer. */
function SessionCall({ session, onOpen }: { session: SessionOut; onOpen: () => void }) {
  const title = sessionName(session).text;
  return (
    <Stack direction="row" spacing={1.5} alignItems="center" sx={{ px: 2, py: 0.75 }} aria-label={`Decision: ${title}`} role="group">
      <Tooltip title="Agent session">
        <Box sx={{ display: "flex", color: "text.secondary" }}>
          <TerminalOutlined sx={{ fontSize: 16 }} />
        </Box>
      </Tooltip>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Link component="button" type="button" color="text.primary" underline="hover" onClick={onOpen} sx={{ display: "block", maxWidth: "100%", textAlign: "left", fontSize: 14, fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {title}
        </Link>
        <Typography variant="caption" color="text.secondary" component="div" noWrap aria-label="References">
          Session waiting for you · {session.cli}
          {session.model ? ` · ${modelName(session.model)}` : ""} · {shortPath(session.project_dir)}
          {session.last_event_at ? ` · ${relativeTime(session.last_event_at)}` : ""}
        </Typography>
      </Box>
      <Button size="small" variant="contained" color="warning" onClick={onOpen} sx={{ whiteSpace: "nowrap", textTransform: "none" }}>
        Answer
      </Button>
    </Stack>
  );
}

/**
 * Everything waiting for a decision of yours, across sources, on top of the home: what agents left to you
 * (``charles propose``) and sessions stopped on a permission or a question. One line each, with where it comes
 * from (references); oldest waiting first, then the decisions an agent is already acting on.
 */
export function YourCall({
  proposals,
  sessions,
  items,
  onOpenItem,
}: {
  proposals: ProposalOut[];
  /** Online sessions: those waiting for you are decisions too. */
  sessions: SessionOut[];
  /** Inbox items (open and snoozed), to link each decision to the one it belongs to. */
  items: ItemOut[];
  /** Open an item's details in the work list (the decision's panel closes). */
  onOpenItem: (item: ItemOut) => void;
}) {
  const [openId, setOpenId] = useState<number | null>(null);
  const [sessionId, setSessionId] = useState<number | null>(null);
  const leads = groupByMr(items).leads;
  const byRef = new Map(leads.flatMap((i) => {
    const ref = refOf(i);
    return ref ? [[ref, i] as const] : [];
  }));
  const itemFor = (p: ProposalOut) => byRef.get(p.ref);
  const calls: Call[] = [
    ...proposals.map((p): Call => ({ kind: "proposal", proposal: p, waiting: p.status === "open", at: p.created_at })),
    ...sessions.filter((s) => s.status === "waiting").map((s): Call => ({ kind: "session", session: s, waiting: true, at: s.last_event_at ?? "" })),
  ].sort((a, b) => Number(b.waiting) - Number(a.waiting) || a.at.localeCompare(b.at));
  if (calls.length === 0) return null;
  const waiting = calls.filter((c) => c.waiting).length;
  const opened = proposals.find((p) => p.id === openId);
  const session = sessions.find((s) => s.id === sessionId);
  const openItem = (item: ItemOut) => {
    setOpenId(null);
    onOpenItem(item);
  };

  return (
    <Section
      title="Your call"
      count={calls.length}
      note={
        waiting > 0 && (
          <Typography variant="caption" color="warning.main">
            {waiting} waiting for you
          </Typography>
        )
      }
    >
      <Paper variant="outlined" sx={{ overflow: "hidden" }}>
        {calls.map((c, i) => (
          <Fragment key={c.kind === "proposal" ? `p${c.proposal.id}` : `s${c.session.id}`}>
            {i > 0 && <Divider />}
            {c.kind === "session" ? (
              <SessionCall session={c.session} onOpen={() => setSessionId(c.session.id)} />
            ) : (
              <ProposalCall proposal={c.proposal} item={itemFor(c.proposal)} active={c.proposal.id === openId} onOpen={() => setOpenId(c.proposal.id)} onOpenItem={openItem} />
            )}
          </Fragment>
        ))}
      </Paper>
      {opened && <YourCallDetail proposal={opened} item={itemFor(opened)} onOpenItem={openItem} onClose={() => setOpenId(null)} />}
      {session && <ConversationDrawer key={session.id} session={session} onClose={() => setSessionId(null)} />}
    </Section>
  );
}

/** A decision an agent left to you: its source, title and references; Decide opens it in the side panel. */
function ProposalCall({
  proposal: p,
  item,
  active,
  onOpen,
  onOpenItem,
}: {
  proposal: ProposalOut;
  item?: ItemOut;
  active: boolean;
  onOpen: () => void;
  onOpenItem: (item: ItemOut) => void;
}) {
  const isOpen = p.status === "open";
  const queryClient = useQueryClient();
  const resolve = useMutation({
    mutationFn: () => api.dismissProposal(p.id),
    meta: { success: "Marked resolved" },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["proposals"] }),
  });
  return (
    <Stack direction="row" spacing={1.5} alignItems="center" sx={{ px: 2, py: 0.75, bgcolor: active ? "action.selected" : undefined }} aria-label={`Decision: ${p.title}`} role="group">
      <SourceIcon proposal={p} />
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Link component="button" type="button" color="text.primary" underline="hover" onClick={onOpen} sx={{ display: "block", maxWidth: "100%", textAlign: "left", fontSize: 14, fontWeight: isOpen ? 700 : 400, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {p.title}
        </Link>
        <References proposal={p} item={item} onOpenItem={onOpenItem} />
      </Box>
      {isOpen ? (
        <Button size="small" variant="contained" color="warning" onClick={onOpen} sx={{ whiteSpace: "nowrap", textTransform: "none" }}>
          Decide
        </Button>
      ) : (
        <Chip size="small" color="info" variant="outlined" label="Agent on it" />
      )}
      <Tooltip title="Mark resolved: done, handled elsewhere or no longer relevant">
        <span>
          <IconButton size="small" aria-label={`Mark resolved: ${p.title}`} disabled={resolve.isPending} onClick={() => resolve.mutate()}>
            <DoneOutlined fontSize="small" />
          </IconButton>
        </span>
      </Tooltip>
    </Stack>
  );
}
