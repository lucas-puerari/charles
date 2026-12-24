"use client";

import ChatBubbleOutline from "@mui/icons-material/ChatBubbleOutlineOutlined";
import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";

import { CommentThread } from "@/components/CommentThread";
import { AvatarStack, CardSection, CopyButton, FactList, SidePanel } from "@/ui-kit";
import type { ItemOut, ProposalOut, RunOut } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import {
  approversOf,
  dependsOnOf,
  dueOf,
  branchState,
  epicOf,
  filesOf,
  isBot,
  itemTime,
  kindLabel,
  labelsOf,
  pipelineUrl,
  priorityOf,
  refOf,
  shortRef,
  sourceLabel,
  threadOf,
} from "@/lib/items";
import { sessionsUrl } from "@/lib/urls";

import { BrandIcon } from "@/components/BrandIcon";
import type { RowHandlers } from "@/components/FastActions";
import { PrimaryAction, SecondaryButtons, StatusPicker } from "@/components/FastActions";
import { DependsOn, authorOf, ciOf, displayTitle, pageOf, threadsOf, whyLabel } from "@/components/InboxRow";
import { DecidedList } from "@/components/DecidedList";
import { ProposalChat } from "@/components/ProposalChat";

const RUN_LABEL: Record<RunOut["status"], string> = {
  queued: "Starting",
  running: "Working",
  done: "Finished",
  failed: "Failed",
};

const RUN_COLOR: Record<RunOut["status"], "info" | "success" | "error"> = {
  queued: "info",
  running: "info",
  done: "success",
  failed: "error",
};

const when = (iso: string) => `${relativeTime(iso)} · ${new Date(iso).toLocaleString()}`;

/**
 * A run's outcome without the CLI's own leading warnings ("Warning: No project session found…"): they are
 * about the CLI, not the work, and push the outcome out of view. The full conversation keeps them.
 */
export function runOutcome(result: string): string {
  const lines = result.split("\n");
  const start = lines.findIndex((line) => !/^\s*(warning|warn)\b[:\s]/i.test(line));
  return (start === -1 ? "" : lines.slice(start).join("\n").trim()) || result;
}

/** The session Charles started on the item: state, where to follow it, and its outcome. */
function RunBlock({ run }: { run: RunOut }) {
  return (
    <Stack spacing={1.25}>
      <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
        <Chip size="small" label={RUN_LABEL[run.status]} color={RUN_COLOR[run.status]} />
        <Typography
          variant="body2"
          sx={{ color: "text.secondary", flex: 1 }}>
          {run.cli ?? "agent"} · {relativeTime(run.finished_at ?? run.created_at)}
        </Typography>
        <Button component={NextLink} href={sessionsUrl(run.session_id)} size="small">
          {run.session_id ? "Open conversation" : "Sessions"}
        </Button>
      </Stack>
      {run.result && (
        <Box
          component="pre"
          sx={{ m: 0, p: 1.25, maxHeight: 260, overflow: "auto", fontSize: 12, whiteSpace: "pre-wrap", bgcolor: "action.hover", borderRadius: 1 }}
        >
          {runOutcome(run.result)}
        </Box>
      )}
    </Stack>
  );
}

/** The item in full, with every action, in the side panel. */
export function InboxDetail({
  item,
  onClose,
  onUnsnooze,
  linked = [],
  proposals = [],
  ...handlers
}: {
  item: ItemOut;
  onClose: () => void;
  onUnsnooze: (item: ItemOut) => void;
  linked?: ItemOut[];
  /** Threads of this merge request an agent left to you (see ``ProposalChat``). */
  proposals?: ProposalOut[];
} & RowHandlers) {
  const source = sourceLabel(item);
  const ref = shortRef(item);
  const ci = ciOf(item);
  const threads = threadsOf(item);
  const author = authorOf(item);
  const page = pageOf(item);
  const snoozed = item.state === "snoozed";
  const pipeline = pipelineUrl(item);
  const p = item.payload;
  const branch = branchState(item);
  // Decisions already taken on it: what agents asked and how it ended, so a question asked again shows as such.
  const itemRef = refOf(item);

  return (
    <SidePanel
      label="Item details"
      closeLabel="Close details"
      onClose={onClose}
      icon={<BrandIcon kind={item.brand} size={18} />}
      overline={[source, ref].filter(Boolean).join(" · ")}
      title={displayTitle(item)}
      chips={
        <>
          {/* A task's kind is its status: the picker under the title already shows it. */}
          {!item.actions.includes("set_status") && <Chip size="small" variant="outlined" label={kindLabel(item)} />}
          {item.unread && <Chip size="small" color="info" label="New" />}
          {snoozed && <Chip size="small" color="warning" variant="outlined" label="Snoozed" />}
          {isBot(item) && <Chip size="small" variant="outlined" label="Dependency bot" />}
          {ci && <Chip size="small" variant="outlined" label={`CI ${ci.label.toLowerCase()}`} sx={{ color: ci.color, borderColor: ci.color }} />}
          {threads !== null && threads > 0 && (
            <Chip size="small" color="warning" variant="outlined" icon={<ChatBubbleOutline />} label={`${threads} open thread${threads > 1 ? "s" : ""}`} />
          )}
        </>
      }
      headerActions={
        item.url && (
          <>
            <CopyButton text={item.url} label="Copy link" />
            <Tooltip title={`Open in ${source}`}>
              <IconButton size="small" aria-label={`Open in ${source}`} href={item.url} target="_blank" rel="noopener noreferrer">
                <OpenInNewOutlined fontSize="small" />
              </IconButton>
            </Tooltip>
          </>
        )
      }
      actions={
        <>
          {snoozed ? (
            <Button size="small" variant="contained" onClick={() => onUnsnooze(item)}>
              Unsnooze
            </Button>
          ) : (
            <PrimaryAction item={item} onStartSession={handlers.onStartSession} emphasis />
          )}
          {!snoozed && <SecondaryButtons item={item} onStartSession={handlers.onStartSession} />}
          <StatusPicker item={item} />
          <Box sx={{ flex: 1 }} />
          {!snoozed && (
            <Button size="small" onClick={(e) => handlers.onSnooze(item, e.currentTarget)}>
              Snooze
            </Button>
          )}
          <Button size="small" onClick={() => handlers.onToggleRead(item)}>
            {item.unread ? "Mark read" : "Mark unread"}
          </Button>
          <Button size="small" onClick={() => handlers.onDone(item)}>
            Done
          </Button>
        </>
      }
    >
      {proposals.length > 0 && (
        <CardSection title="Needs you">
          {proposals.map((p) => (
            <ProposalChat key={p.id} proposal={p} />
          ))}
        </CardSection>
      )}
      {itemRef && <DecidedList itemRef={itemRef} />}
      {threadOf(item).length > 0 && (
        <CardSection title="Thread">
          <CommentThread comments={threadOf(item)} />
        </CardSection>
      )}
      <CardSection title="Details">
        <FactList
          facts={[
            item.project ? { label: "Project", value: item.project } : null,
            page ? { label: "Page", value: page } : null,
            author ? { label: item.work === "reply" ? "From" : "Author", value: author } : null,
            typeof p.created_by === "string" ? { label: "Created by", value: p.created_by } : null,
            ci ? { label: "CI", value: `${ci.mark} ${ci.label}` } : null,
            threads !== null ? { label: "Open threads", value: threads } : null,
            whyLabel(item) ? { label: "Why you", value: whyLabel(item) } : null,
            typeof p.comments === "number" ? { label: "Messages", value: p.comments } : null,
            typeof p.estimate_h === "number" ? { label: "Estimate", value: `${p.estimate_h} h` } : null,
            dependsOnOf(item).length ? { label: "Depends on", value: <DependsOn item={item} /> } : null,
            p.sprint_active === true ? { label: "Sprint", value: "Current sprint" } : null,
            branch ? { label: "Merge state", value: branch.detail } : null,
            pipeline ? { label: "Pipeline", value: <Link href={pipeline} target="_blank" rel="noopener noreferrer">Open pipeline</Link> } : null,
            typeof p.approvals_left === "number" ? { label: "Approvals needed", value: p.approvals_left } : null,
            approversOf(item).length > 0 ? { label: "Approved by", value: <AvatarStack names={approversOf(item)} max={6} /> } : null,
            typeof p.source_branch === "string"
              ? { label: "Branch", value: `${p.source_branch} → ${typeof p.target_branch === "string" ? p.target_branch : "?"}` }
              : null,
            filesOf(item) !== null ? { label: "Changed files", value: filesOf(item) } : null,
            labelsOf(item).length ? { label: "Labels", value: labelsOf(item).join(", ") } : null,
            typeof p.task_id === "string" && p.task_id !== ref ? { label: "Task", value: p.task_id } : null,
            priorityOf(item) ? { label: "Priority", value: priorityOf(item) } : null,
            epicOf(item) ? { label: "Epic", value: epicOf(item) } : null,
            dueOf(item) ? { label: "Due", value: new Date(`${String(dueOf(item)).slice(0, 10)}T00:00:00`).toLocaleDateString() } : null,
            linked.length
              ? {
                  label: item.work === "task" ? "Merge requests" : "Task",
                  value: (
                    <Stack spacing={0.25}>
                      {linked.map((o) => (
                        <Link key={o.id} href={o.url ?? undefined} target="_blank" rel="noopener noreferrer">
                          {`${shortRef(o) ?? ""} ${o.title}`.trim()}
                        </Link>
                      ))}
                    </Stack>
                  ),
                }
              : null,
            { label: "Changed", value: when(itemTime(item)) },
            { label: "In Charles since", value: when(item.first_seen_at) },
            snoozed && item.snooze_until ? { label: "Snoozed until", value: new Date(item.snooze_until).toLocaleString() } : null,
          ]}
        />
      </CardSection>
      {item.run && (
        <CardSection title="Session">
          <RunBlock run={item.run} />
        </CardSection>
      )}
    </SidePanel>
  );
}
