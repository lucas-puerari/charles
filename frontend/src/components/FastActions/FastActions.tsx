"use client";

import ArrowDropDown from "@mui/icons-material/ArrowDropDown";
import CheckCircle from "@mui/icons-material/CheckCircle";
import MoreHoriz from "@mui/icons-material/MoreHoriz";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import LinearProgress from "@mui/material/LinearProgress";
import Link from "@mui/material/Link";
import ListItemText from "@mui/material/ListItemText";
import Menu from "@mui/material/Menu";
import Stack from "@mui/material/Stack";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import NextLink from "next/link";
import { useState, type MouseEvent, type ReactNode } from "react";

import { ChatBubble } from "@/components/ChatBubble";
import { CommentThread } from "@/components/CommentThread";
import { api, type ItemOut } from "@/lib/api";
import { sessionsUrl } from "@/lib/urls";
import { ConfirmDialog, FormDialog, MessageComposer } from "@/ui-kit";
import {
  commentsSinceRun,
  draftChatOf,
  drafting,
  isBot,
  pipelineUrl,
  primaryAction,
  replyDraftOf,
  secondaryActions,
  sessionLabel,
  shortRef,
  sourceLabel,
  threadOf,
  workGroup,
  type ConfirmAction,
  type WriteAction,
} from "@/lib/items";

/** A write waiting for your confirmation, and the toast once it is done; a reply has its own dialog. */
interface Pending {
  action: Exclude<WriteAction, "reply">;
  body: { status?: string };
  title: string;
  text: string;
  done: string;
}

// A run's result shows in full up to this length; a longer one is the agent's report, read in its session.
const RESULT_SHOWN = 300;

const RUN_LABEL = { queued: "Session starting", running: "Session working", done: "Session finished", failed: "Session failed" };

/** The statuses the item's provider lets it move to (a task database's status options). */
function useStatusOptions(item: ItemOut, enabled: boolean): string[] {
  const statuses = useQuery({
    queryKey: ["statuses", item.source],
    queryFn: () => api.itemStatuses(item.id),
    enabled,
    staleTime: 5 * 60_000,
  });
  return statuses.data ?? [];
}

const stop = (e: MouseEvent) => e.stopPropagation();

/** What a write on an item sends, and its success toast. */
interface Write {
  action: WriteAction;
  body: { status?: string; text?: string };
  done: string;
}

const STATUS_COLOR: Record<string, "info" | "warning"> = { doing: "info", in_review: "warning" };

/** Button label of each confirmed write. */
export const ACTION_LABEL: Record<ConfirmAction, string> = {
  approve: "Approve",
  merge: "Merge",
  rebase: "Rebase",
  recreate: "Ask Renovate to rebase",
  retry_pipeline: "Retry pipeline",
};

/** The confirmation of a write: what will happen, as you, and whether Charles can undo it. */
function confirmation(item: ItemOut, action: ConfirmAction): Pending {
  const where = `${sourceLabel(item)}${shortRef(item) ? ` ${shortRef(item)}` : ""}`;
  const target = typeof item.payload.target_branch === "string" ? item.payload.target_branch : "its target branch";
  const text = {
    approve: `${item.review_clean ? "The agent's review found nothing to report on its current head. " : ""}Approve ${where} "${item.title}" as you?`,
    merge:
      item.kind === "review_requested" && isBot(item)
        ? `Approve (if your approval is still needed) and merge ${where} "${item.title}" now, as you? This cannot be undone from Charles.`
        : `Merge ${where} "${item.title}" now? This cannot be undone from Charles.`,
    rebase: `Rebase ${where} "${item.title}" onto ${target}? ${sourceLabel(item)} updates the branch and starts a new pipeline.`,
    recreate: `It conflicts with ${target}. Tick Renovate's rebase checkbox on ${where} "${item.title}"? Renovate recreates the branch at its next run, and a new pipeline starts.`,
    retry_pipeline: `Retry the failed jobs of the pipeline of ${where} "${item.title}"?`,
  }[action];
  // The host only accepts a rebase or a retry here: it runs it afterwards, so the toast does not say it is done.
  const done = {
    approve: `Approved ${where}`,
    merge: `Merged ${where}`,
    rebase: `Rebase requested on ${where}`,
    recreate: `Renovate asked to recreate ${where}`,
    retry_pipeline: `Pipeline retry started on ${where}`,
  }[action];
  return { action, body: {}, title: ACTION_LABEL[action], text, done };
}

/**
 * Every write on an item, behind a confirmation: ``ask`` opens the confirm dialog of an action, ``reply`` the
 * reply box, ``pickStatus`` the status menu. Render ``dialogs`` once where the hook is used.
 * The dialog stays while the write runs (its button spins), closes once it is done; a toast says how it ended.
 */
function useItemActions(item: ItemOut) {
  const queryClient = useQueryClient();
  const [pending, setPending] = useState<Pending | null>(null);
  const [replying, setReplying] = useState(false);
  // What you typed; until you type, the box shows the agent's draft (it fills in once the draft lands).
  const [typed, setTyped] = useState<string | null>(null);
  const [menu, setMenu] = useState<HTMLElement | null>(null);
  const statuses = useStatusOptions(item, menu !== null);
  const current = typeof item.payload.status === "string" ? item.payload.status : null;
  const agentDraft = replyDraftOf(item);
  const text = typed ?? agentDraft ?? "";
  const thread = threadOf(item);
  const chat = draftChatOf(item);
  const busyDrafting = drafting(item);
  // Why the box is empty after a run: the thread moved past its draft, or it saved none.
  const lastRun = !busyDrafting && !agentDraft && item.run?.finished_at ? item.run : null;
  const newComments = lastRun ? commentsSinceRun(item) : 0;
  // What you tell the agent about the draft; empty, the button just drafts (again).
  const [feedback, setFeedback] = useState("");
  const edited = typed !== null && typed !== agentDraft && typed.trim() !== "";
  const askDraft = useMutation({
    // Your edits go along: the agent drafts again from the box as you left it, not from its last draft.
    mutationFn: () => api.draftReply(item.id, { ...(feedback.trim() && { feedback: feedback.trim() }), ...(edited && { current: typed }) }),
    meta: { success: "Drafting a reply: it shows up here when ready" },
    onSuccess: () => {
      setFeedback("");
      setTyped(null); // the next draft fills the box; it starts from your edits
      void queryClient.invalidateQueries({ queryKey: ["inbox"] });
    },
  });
  const draftLabel = feedback.trim() ? "Send feedback" : agentDraft ? "Draft again" : "Draft with agent";
  const run = useMutation({
    mutationFn: (w: Write) => api.itemAction(item.id, w.action, w.body),
    meta: { success: (_data, w) => (w as Write).done },
    onSuccess: () => {
      setPending(null);
      setReplying(false);
      setTyped(null);
      void queryClient.invalidateQueries({ queryKey: ["inbox"] });
    },
  });

  const dialogs: ReactNode = (
    <span onClick={stop} onKeyDown={(e) => e.stopPropagation()}>
      <Menu anchorEl={menu} open={menu !== null} onClose={() => setMenu(null)}>
        {statuses.map((s) => (
          <MenuItem
            key={s}
            selected={s === current}
            disabled={s === current}
            onClick={() => {
              setMenu(null);
              setPending({
                action: "set_status",
                body: { status: s },
                title: "Change status",
                text: `Move "${item.title}" from ${current ?? "its status"} to ${s} in ${sourceLabel(item)}?`,
                done: `Moved to ${s}`,
              });
            }}
          >
            {s}
          </MenuItem>
        ))}
        {statuses.length === 0 && <MenuItem disabled>Loading statuses…</MenuItem>}
      </Menu>

      <ConfirmDialog
        open={pending !== null}
        title={pending?.title}
        confirmLabel={pending?.title ?? ""}
        color={pending?.action === "merge" ? "success" : "primary"}
        busy={run.isPending}
        onConfirm={() => pending && run.mutate(pending)}
        onClose={() => setPending(null)}
      >
        {pending?.text}
      </ConfirmDialog>

      {replying && (
        <FormDialog
          title="Reply on Notion"
          submitLabel="Send reply"
          maxWidth="lg"
          canSubmit={text.trim() !== ""}
          submitting={run.isPending}
          dirty={(typed ?? "").trim() !== "" || feedback.trim() !== ""}
          onSubmit={() => run.mutate({ action: "reply", body: { text }, done: "Reply sent" })}
          onClose={() => setReplying(false)}
        >
          <Stack direction={{ xs: "column", md: "row" }} spacing={3} sx={{ alignItems: "stretch" }}>
            <Stack spacing={1.5} sx={{ flex: 1, minWidth: 0 }} component="section" aria-label="Thread and reply">
              <Typography variant="subtitle2">{typeof item.payload.page === "string" ? item.payload.page : item.title}</Typography>
              {thread.length > 0 ? (
                <CommentThread comments={thread} />
              ) : (
                <Typography variant="body2" sx={{ color: "text.secondary" }}>
                  {item.title}
                </Typography>
              )}
              <TextField
                autoFocus
                fullWidth
                multiline
                minRows={8}
                maxRows={20}
                label="Your reply"
                value={text}
                onChange={(e) => setTyped(e.target.value)}
                slotProps={{ htmlInput: { maxLength: 2000 } }}
                helperText={`${text.length}/2000`}
              />
              {typed !== null && agentDraft !== null && typed !== agentDraft && (
                <Button size="small" onClick={() => setTyped(null)} sx={{ textTransform: "none", alignSelf: "flex-start" }}>
                  Use the agent&apos;s draft
                </Button>
              )}
            </Stack>
            <Stack
              spacing={1.5}
              sx={{ flex: 1, minWidth: 0, borderLeft: { md: 1 }, borderColor: { md: "divider" }, pl: { md: 3 } }}
              component="section"
              aria-label="Agent"
            >
              <Typography variant="subtitle2">Chat with the agent</Typography>
              {chat.length > 0 ? (
                <Stack spacing={1} role="log" aria-label="Chat with the agent">
                  {chat.map((m, i) => (
                    <ChatBubble key={i} role={m.role} text={m.text} at={m.at} plain />
                  ))}
                </Stack>
              ) : lastRun && newComments > 0 ? (
                <Typography variant="body2" role="note" sx={{ color: "text.secondary" }}>
                  {newComments === 1 ? "A new comment" : `${newComments} new comments`} since the agent&apos;s last
                  draft: draft again to answer {newComments === 1 ? "it" : "them"}.
                </Typography>
              ) : (
                !busyDrafting && (
                  <Typography variant="body2" sx={{ color: "text.secondary" }}>
                    Ask the agent for a draft, with instructions if you like; then tell it what to change.
                  </Typography>
                )
              )}
              {lastRun && newComments === 0 && (
                <Typography
                  variant="caption"
                  role="note"
                  sx={{ color: "text.secondary", whiteSpace: "pre-line" }}>
                  The agent&apos;s last run ended without a draft
                  {lastRun.result && lastRun.result.length <= RESULT_SHOWN ? `: ${lastRun.result.trim()}` : "."}
                  {lastRun.session_id !== null && (
                    <>
                      {" "}
                      <Link component={NextLink} href={sessionsUrl(lastRun.session_id)}>
                        See its session
                      </Link>
                    </>
                  )}
                </Typography>
              )}
              {busyDrafting && (
                <Stack spacing={0.5} role="status" aria-label="Drafting">
                  <LinearProgress />
                  <Typography variant="caption" sx={{ color: "text.secondary" }}>
                    An agent reads the page and, when the thread asks, the code; it never posts. The draft lands in your reply.
                  </Typography>
                </Stack>
              )}
              <MessageComposer
                label={agentDraft ? "Feedback on the draft" : "Instructions for the agent (optional)"}
                value={feedback}
                onChange={setFeedback}
                onSend={() => askDraft.mutate()}
                sendLabel={draftLabel}
                canSend
                sending={askDraft.isPending}
                disabled={busyDrafting}
                maxLength={2000}
              />
            </Stack>
          </Stack>
        </FormDialog>
      )}
    </span>
  );

  return {
    current,
    dialogs,
    ask: (action: ConfirmAction) => setPending(confirmation(item, action)),
    reply: () => {
      setTyped(null);
      setReplying(true);
    },
    pickStatus: (anchor: HTMLElement) => setMenu(anchor),
  };
}

/**
 * The one action of the Action column (see ``primaryAction``). Every write to GitLab or Notion is confirmed first.
 * Outlined in a row, where every row has one; ``emphasis`` (the details panel) fills it, the next step among several.
 * Never green: in Mono, color marks state, not actions.
 */
export function PrimaryAction({
  item,
  onStartSession,
  emphasis = false,
}: {
  item: ItemOut;
  onStartSession: (item: ItemOut) => void;
  emphasis?: boolean;
}) {
  const primary = primaryAction(item);
  const act = useItemActions(item);

  if (primary === "none") {
    // Renovate was asked to recreate its conflicting branch: nothing to do until it does.
    return isBot(item) && item.payload.conflicts === true && item.payload.renovate_rebase === "ticked" ? (
      <Tooltip title="Renovate recreates the branch at its next run; then the pipeline runs">
        <Chip size="small" label="Waiting for Renovate" />
      </Tooltip>
    ) : null;
  }
  // While a session works on it the row shows that; once it ended (done or failed) you can start another.
  if (primary === "start_session" && item.run && (item.run.status === "queued" || item.run.status === "running")) {
    return (
      <Chip
        size="small"
        color="info"
        label={RUN_LABEL[item.run.status]}
        component={NextLink}
        href="/sessions"
        clickable
        onClick={stop}
      />
    );
  }

  const [label, onClick] =
    primary === "start_session"
      ? [sessionLabel(item), () => onStartSession(item)]
      : primary === "reply"
        ? ["Reply", act.reply]
        : [ACTION_LABEL[primary], () => act.ask(primary)];
  // The agent reviewed the current head and found nothing: the check (a state, so green) says why Approve is here.
  const clean = primary === "approve" && item.review_clean;
  const control = (
    <Button
      size="small"
      variant={emphasis ? "contained" : "outlined"}
      onClick={onClick}
      startIcon={clean ? <CheckCircle sx={{ color: "success.main" }} /> : undefined}
      // Sentence case: a column of uppercase buttons shouts, and "Resolve conflicts" must fit the column.
      sx={{ whiteSpace: "nowrap", textTransform: "none" }}
    >
      {label}
    </Button>
  );
  return (
    <span onClick={stop} onKeyDown={(e) => e.stopPropagation()}>
      {clean ? <Tooltip describeChild title="The agent's review found nothing to report on the current head">{control}</Tooltip> : control}
      {act.dialogs}
    </span>
  );
}

/** A task's status as a compact chip; a click lists the statuses its provider offers, a pick asks to confirm. */
export function StatusPicker({ item }: { item: ItemOut }) {
  const act = useItemActions(item);
  if (!item.actions.includes("set_status")) return null;
  return (
    <span onClick={stop} onKeyDown={(e) => e.stopPropagation()}>
      <Chip
        size="small"
        variant="outlined"
        color={STATUS_COLOR[workGroup(item)] ?? "default"}
        label={act.current ?? "No status"}
        icon={<ArrowDropDown />}
        onClick={(e) => act.pickStatus(e.currentTarget)}
        sx={{ flexDirection: "row-reverse", "& .MuiChip-icon": { ml: -0.5, mr: 0.25 } }}
      />
      {act.dialogs}
    </span>
  );
}

/** The other actions of an item, as buttons: the details panel shows every action. */
export function SecondaryButtons({ item, onStartSession }: { item: ItemOut; onStartSession: (item: ItemOut) => void }) {
  const act = useItemActions(item);
  const primary = primaryAction(item);
  return (
    <>
      {primary !== "start_session" && (
        <Button size="small" variant="outlined" onClick={() => onStartSession(item)}>
          {sessionLabel(item)}
        </Button>
      )}
      {secondaryActions(item).map((a) => (
        <Button key={a} size="small" variant="outlined" onClick={() => act.ask(a)}>
          {ACTION_LABEL[a]}
        </Button>
      ))}
      {act.dialogs}
    </>
  );
}

/** "Start a session: Review"; a label that already says session stays as it is. */
function sessionMenuLabel(item: ItemOut): string {
  const label = sessionLabel(item);
  return /session/i.test(label) ? label : `Start a session: ${label}`;
}

export interface RowHandlers {
  onStartSession: (item: ItemOut) => void;
  onSnooze: (item: ItemOut, anchor: HTMLElement) => void;
  onDone: (item: ItemOut) => void;
  onToggleRead: (item: ItemOut) => void;
}

/**
 * ⋯ menu of a row: links, the actions that are not the primary one, then snooze, read state and done.
 * ``also``: the other open items of the same merge request, each with its own session (e.g. resolve conflicts
 * on a row whose button fixes the pipeline).
 */
export function RowMenu({ item, also = [], onStartSession, onSnooze, onDone, onToggleRead }: { item: ItemOut; also?: ItemOut[] } & RowHandlers) {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const act = useItemActions(item);
  const close = () => setAnchor(null);
  const source = sourceLabel(item);
  const pipeline = pipelineUrl(item);
  const others = secondaryActions(item);
  const then = (fn: () => void) => () => {
    close();
    fn();
  };

  return (
    <span onClick={stop} onKeyDown={(e) => e.stopPropagation()}>
      <IconButton size="small" aria-label="More actions" onClick={(e) => setAnchor(e.currentTarget)}>
        <MoreHoriz fontSize="small" />
      </IconButton>
      <Menu anchorEl={anchor} open={anchor !== null} onClose={close}>
        {item.url && (
          <MenuItem component="a" href={item.url} target="_blank" rel="noopener noreferrer" onClick={close}>
            <ListItemText>Open in {source}</ListItemText>
          </MenuItem>
        )}
        {item.run && (
          <MenuItem component={NextLink} href={sessionsUrl(item.run.session_id)} onClick={close}>
            <ListItemText>Open last session ({RUN_LABEL[item.run.status].replace("Session ", "")})</ListItemText>
          </MenuItem>
        )}
        {pipeline && (
          <MenuItem component="a" href={pipeline} target="_blank" rel="noopener noreferrer" onClick={close}>
            <ListItemText>Open pipeline</ListItemText>
          </MenuItem>
        )}
        {primaryAction(item) !== "start_session" && (
          <MenuItem onClick={then(() => onStartSession(item))}>
            <ListItemText>{sessionMenuLabel(item)}</ListItemText>
          </MenuItem>
        )}
        {also.map((o) => (
          <MenuItem key={o.id} onClick={then(() => onStartSession(o))}>
            <ListItemText>{sessionMenuLabel(o)}</ListItemText>
          </MenuItem>
        ))}
        {others.map((a) => (
          <MenuItem key={a} onClick={then(() => act.ask(a))}>
            <ListItemText>{ACTION_LABEL[a]}…</ListItemText>
          </MenuItem>
        ))}
        <Divider />
        {item.state !== "snoozed" && (
          <MenuItem
            onClick={() => {
              const at = anchor;
              close();
              if (at) onSnooze(item, at);
            }}
          >
            <ListItemText>Snooze…</ListItemText>
          </MenuItem>
        )}
        <MenuItem onClick={then(() => onToggleRead(item))}>
          <ListItemText>{item.unread ? "Mark as read" : "Mark as unread"}</ListItemText>
        </MenuItem>
        <MenuItem onClick={then(() => onDone(item))}>
          <ListItemText>Done</ListItemText>
        </MenuItem>
      </Menu>
      {act.dialogs}
    </span>
  );
}
