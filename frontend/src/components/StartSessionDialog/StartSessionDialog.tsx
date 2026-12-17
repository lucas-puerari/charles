"use client";

import TerminalOutlined from "@mui/icons-material/TerminalOutlined";
import Box from "@mui/material/Box";
import Link from "@mui/material/Link";
import ListSubheader from "@mui/material/ListSubheader";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import NextLink from "next/link";
import { useState } from "react";

import { CardSection, FormPanel, MarkdownView } from "@/ui-kit";
import { RepoPicker } from "@/components/RepoPicker";
import { api, type ItemOut, type PromptOut, type RunIn } from "@/lib/api";
import { fillPrompt, promptFor } from "@/lib/items";

/** Start a session of an agent CLI on an inbox item; it runs headless in a worktree and shows up in Sessions. */
export function StartSessionDialog({
  initial,
  item,
  onClose,
}: {
  initial: RunIn | null;
  /** The inbox item it starts from: its kind's prompt is preselected and filled with its fields. */
  item?: ItemOut;
  onClose: () => void;
}) {
  return initial ? <StartForm initial={initial} item={item} onClose={onClose} /> : null;
}

/** "agent:<id>" runs an agent (its prompt, model and CLI); "cli:<name>" a bare CLI. */
type Runner = `agent:${number}` | `cli:${string}`;

/** Lines of the instructions shown before "Show all". */
const PREVIEW_LINES = 12;

/**
 * Three choices, each preset: what (a prompt, filled with the item's fields), where (a repository) and with
 * what (an agent, or a bare CLI). The instructions come from the prompt: change them in Prompts.
 */
function StartForm({ initial, item, onClose }: { initial: RunIn; item?: ItemOut; onClose: () => void }) {
  const queryClient = useQueryClient();
  const prompts = useQuery({ queryKey: ["prompts"], queryFn: api.prompts });
  const clis = useQuery({ queryKey: ["run-clis"], queryFn: api.runClis });
  const agents = useQuery({ queryKey: ["agents"], queryFn: api.agents });

  const [promptId, setPromptId] = useState<number | null>(() => {
    const own = item && prompts.data ? promptFor(item, prompts.data) : undefined;
    return own?.id ?? null;
  });
  const [projectDir, setProjectDir] = useState(initial.project_dir);
  const [runner, setRunner] = useState<Runner>(
    initial.agent_id != null ? `agent:${initial.agent_id}` : `cli:${initial.cli}`,
  );
  const [showAll, setShowAll] = useState(false);

  const chosen = prompts.data?.find((p) => p.id === promptId);
  // No prompt for this kind of item (or none chosen yet): what the draft came with.
  const instructions = chosen ? (item ? fillPrompt(chosen.body, item) : chosen.body) : initial.prompt;
  const agent = runner.startsWith("agent:") ? agents.data?.find((a) => `agent:${a.id}` === runner) : undefined;
  const cli = agent?.cli ?? (runner.startsWith("cli:") ? runner.slice(4) : initial.cli);
  const run: RunIn = { ...initial, prompt: instructions, project_dir: projectDir, cli, agent_id: agent?.id ?? null };

  const start = useMutation({
    mutationFn: api.startRun,
    meta: { success: "Session started" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["inbox"] });
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      void queryClient.invalidateQueries({ queryKey: ["agents"] });
      onClose();
    },
  });

  const lines = instructions.split("\n");
  const long = lines.length > PREVIEW_LINES;

  return (
    <FormPanel
      overline="Start a session"
      icon={<TerminalOutlined fontSize="small" />}
      title={initial.title}
      onClose={onClose}
      onSubmit={() => start.mutate(run)}
      canSubmit={Boolean(instructions.trim() && projectDir.trim() && cli)}
      submitting={start.isPending}
      dirty={false}
      allowUnchanged
      submitLabel="Start"
    >
      <CardSection title="What">
        <TextField
          select
          label="Prompt"
          value={promptId ?? ""}
          // Only prompt ids are offered: the value is always one of them.
          onChange={(e) => setPromptId(Number(e.target.value))}
          helperText={chosen ? undefined : "No prompt for this kind of item: it starts from the title and link"}
        >
          {(prompts.data ?? []).map((p: PromptOut) => (
            <MenuItem key={p.id} value={p.id}>
              {p.name}
            </MenuItem>
          ))}
        </TextField>
        <Box
          role="region"
          aria-label="Instructions"
          sx={{ px: 1.5, py: 0.5, bgcolor: "action.hover", borderRadius: 1, wordBreak: "break-word" }}
        >
          <MarkdownView source={showAll || !long ? instructions : `${lines.slice(0, PREVIEW_LINES).join("\n")}\n\n…`} />
        </Box>
        <Stack direction="row" spacing={2} sx={{ alignItems: "center" }}>
          {long && (
            <Link component="button" type="button" variant="body2" onClick={() => setShowAll((v) => !v)}>
              {showAll ? "Show less" : `Show all (${lines.length} lines)`}
            </Link>
          )}
          {chosen && (
            <Link component={NextLink} href={`/prompts?id=${chosen.id}`} variant="body2" sx={{ ml: "auto !important" }}>
              Edit this prompt
            </Link>
          )}
        </Stack>
      </CardSection>

      <CardSection title="Where">
        <RepoPicker value={projectDir} onChange={setProjectDir} helperText="It runs in its own worktree of it" onLeave={onClose} />
      </CardSection>

      <CardSection title="With">
        <TextField
          select
          label="Agent or CLI"
          value={runner}
          onChange={(e) => setRunner(e.target.value as Runner)}
          helperText={agent ? `${agent.cli}, with ${agent.prompt_name} before the instructions` : "No agent: the CLI with these instructions only"}
        >
          {(agents.data?.length ?? 0) > 0 && <ListSubheader>Agents</ListSubheader>}
          {agents.data?.map((a) => (
            <MenuItem key={a.id} value={`agent:${a.id}`}>
              {a.name}
            </MenuItem>
          ))}
          <ListSubheader>CLIs</ListSubheader>
          {(clis.data ?? [initial.cli]).map((c) => (
            <MenuItem key={c} value={`cli:${c}`}>
              {c}
            </MenuItem>
          ))}
        </TextField>
      </CardSection>

      <Typography variant="caption" sx={{ color: "text.secondary" }}>
        Runs now, headless; follow it in Sessions.
      </Typography>
    </FormPanel>
  );
}
