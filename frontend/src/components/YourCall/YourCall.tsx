"use client";

import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import TerminalOutlined from "@mui/icons-material/TerminalOutlined";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Divider from "@mui/material/Divider";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { Fragment, useState, type ReactNode } from "react";

import { Section, SidePanel } from "@/ui-kit";
import type { ItemOut, ProposalOut, SessionOut } from "@/lib/api";
import { LocalPath } from "@/components/LocalPath";
import { modelName, relativeTime, sessionName, shortPath } from "@/lib/format";
import { groupByMr, refOf, shortRef } from "@/lib/items";
import { sessionsUrl } from "@/lib/urls";

import { BrandIcon } from "@/components/BrandIcon";
import { ConversationDrawer } from "@/components/Conversation";
import { displayTitle } from "@/components/InboxRow";
import { ProposalChat, lastAgentWords, proposalState, waitingOn, type ProposalState } from "@/components/ProposalChat";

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
    // The project is already the first part: "group/project!7" reads as "!7".
    const ref = proposal.project && proposal.ref.startsWith(proposal.project) ? proposal.ref.slice(proposal.project.length) : proposal.ref;
    parts.push({ key: "item", node: `${ref} (not in the inbox)` });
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
    <Typography
      variant="caption"
      component="div"
      aria-label="References"
      sx={{ color: "text.secondary", display: "flex", flexWrap: "wrap", alignItems: "center", columnGap: 0.75 }}>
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
      overline={OVERLINE[proposalState(proposal)] ?? "Needs you"}
      title={proposal.title}
      chips={<References proposal={proposal} item={item} onOpenItem={onOpenItem} />}
    >
      {(close) => <ProposalChat proposal={proposal} header={false} onAnswered={close} />}
    </SidePanel>
  );
}

/** The panel's overline: whose turn it is. */
const OVERLINE: Partial<Record<ProposalState, string>> = { working: "In progress", waiting: "Waiting on others" };

type Call = { kind: "proposal"; proposal: ProposalOut; at: string } | { kind: "session"; session: SessionOut; at: string };

/** A session stopped on a permission or a question: open its conversation to answer. */
function SessionCall({ session, onOpen }: { session: SessionOut; onOpen: () => void }) {
  const title = sessionName(session).text;
  return (
    <Stack
      direction="row"
      spacing={1.5}
      aria-label={`Decision: ${title}`}
      role="group"
      sx={{ alignItems: "center", px: 2, py: 0.75 }}>
      <Tooltip title="Agent session">
        <Box sx={{ display: "flex", color: "text.secondary" }}>
          <TerminalOutlined sx={{ fontSize: 16 }} />
        </Box>
      </Tooltip>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Link
          component="button"
          type="button"
          underline="hover"
          onClick={onOpen}
          sx={{ color: "text.primary", display: "block", maxWidth: "100%", textAlign: "left", fontSize: 14, fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {title}
        </Link>
        <Typography variant="caption" component="div" noWrap aria-label="References" sx={{ color: "text.secondary" }}>
          Session waiting for you · {session.cli}
          {session.model ? ` · ${modelName(session.model)}` : ""} ·{" "}
          <LocalPath path={session.project_dir}>{shortPath(session.project_dir)}</LocalPath>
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
 * from (references); oldest first. A decision you answered stays below them, In progress, while an agent acts on it.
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
  const open = proposals.filter((p) => p.status === "open");
  const calls: Call[] = [
    ...open.map((p): Call => ({ kind: "proposal", proposal: p, at: p.created_at })),
    ...sessions.filter((s) => s.status === "waiting").map((s): Call => ({ kind: "session", session: s, at: s.last_event_at ?? "" })),
  ].sort((a, b) => a.at.localeCompare(b.at));
  // Answered (an agent acts on them), then waiting on someone else (a merge, a release): nothing for you to do,
  // but in sight after what waits for you, until they come back or close.
  const byUpdate = (a: ProposalOut, b: ProposalOut) => a.updated_at.localeCompare(b.updated_at);
  const working = proposals.filter((p) => p.status === "answered").sort(byUpdate);
  const parked = proposals.filter((p) => p.status === "waiting").sort(byUpdate);
  const rows: Call[] = [...calls, ...[...working, ...parked].map((p): Call => ({ kind: "proposal", proposal: p, at: p.updated_at }))];
  if (rows.length === 0) return null;
  // From all of them: an answered one stays in its panel until the panel has slid out.
  const opened = proposals.find((p) => p.id === openId);
  const session = sessions.find((s) => s.id === sessionId);
  const openItem = (item: ItemOut) => {
    setOpenId(null);
    onOpenItem(item);
  };

  return (
    <Section
      title="Needs you"
      count={calls.length}
      note={
        <Typography variant="caption" sx={{ color: calls.length > 0 ? "warning.main" : "text.secondary" }}>
          {calls.length} waiting for you
          {working.length > 0 && (
            <Box component="span" sx={{ color: "info.main" }}>
              {` · ${working.length} in progress`}
            </Box>
          )}
          {parked.length > 0 && (
            <Box component="span" sx={{ color: "text.secondary" }}>
              {` · ${parked.length} waiting on others`}
            </Box>
          )}
        </Typography>
      }
    >
      <Paper variant="outlined" sx={{ overflow: "hidden" }}>
        {rows.map((c, i) => (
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

/** The chip under a decision that is not new: where it stands. */
const CHIP: Record<Exclude<ProposalState, "new">, { label: string; color: "info" | "warning" | "default" }> = {
  replied: { label: "Agent replied", color: "warning" },
  working: { label: "In progress", color: "info" },
  waiting: { label: "Waiting on others", color: "default" },
  closed: { label: "Closed", color: "default" },
};

/**
 * A decision an agent left to you: its source, title and references, and where it stands. New: Decide. The agent
 * wrote back after your answer (a question, or what stops it): its words show here, Reply. An agent acting on your
 * answer: In progress, Open shows the chat and its session. Waiting on someone else (a merge, a release): what it
 * waits on, Open. Each opens it in the side panel.
 */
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
  const state = proposalState(p);
  // Shown next to the chip: what the agent wrote back, or what it waits on.
  const words = state === "replied" ? lastAgentWords(p) : waitingOn(p);
  return (
    <Stack
      direction="row"
      spacing={1.5}
      aria-label={`Decision: ${p.title}`}
      role="group"
      sx={{ alignItems: "center", px: 2, py: 0.75, bgcolor: active ? "action.selected" : undefined }}>
      <SourceIcon proposal={p} />
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Link
          component="button"
          type="button"
          underline="hover"
          onClick={onOpen}
          sx={{ color: "text.primary", display: "block", maxWidth: "100%", textAlign: "left", fontSize: 14, fontWeight: 700, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {p.title}
        </Link>
        <References proposal={p} item={item} onOpenItem={onOpenItem} />
        {state !== "new" && (
          <Stack direction="row" spacing={0.75} sx={{ alignItems: "center", mt: 0.25, minWidth: 0 }}>
            <Chip
              size="small"
              variant="outlined"
              color={CHIP[state].color}
              label={CHIP[state].label}
              sx={{ height: 20, fontSize: 12, flexShrink: 0 }}
            />
            {words && (
              <Typography variant="caption" noWrap title={words} sx={{ color: "text.secondary", minWidth: 0 }}>
                {words}
              </Typography>
            )}
          </Stack>
        )}
      </Box>
      {state === "working" || state === "waiting" ? (
        <Button size="small" variant="outlined" color={state === "working" ? "info" : "inherit"} onClick={onOpen} sx={{ whiteSpace: "nowrap", textTransform: "none" }}>
          Open
        </Button>
      ) : (
        <Button size="small" variant="contained" color="warning" onClick={onOpen} sx={{ whiteSpace: "nowrap", textTransform: "none" }}>
          {state === "replied" ? "Reply" : "Decide"}
        </Button>
      )}
    </Stack>
  );
}
