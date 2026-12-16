"use client";

import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { CardSection, FormPanel, LinkChip } from "@/ui-kit";
import { AllowedToolsPicker } from "@/components/AllowedToolsPicker";
import { EffortPicker } from "@/components/EffortPicker";
import { ModelPicker } from "@/components/ModelPicker";
import { api, type AgentIn, type AgentOut } from "@/lib/api";

const EMPTY: AgentIn = {
  name: "",
  cli: "claude",
  prompt_id: 0,
  model: null,
  effort: null,
  allowed_tools: [],
};

/** Create (no ``agent``) or edit an agent: a name, an existing prompt, a CLI with its model and effort. Saving runs nothing. */
export function AgentDialog({
  agent,
  onClose,
}: {
  agent: AgentOut | null;
  onClose: () => void;
}) {
  const [form, setForm] = useState<AgentIn>(
    agent
      ? {
          name: agent.name,
          cli: agent.cli,
          prompt_id: agent.prompt_id,
          model: agent.model,
          effort: agent.effort,
          allowed_tools: agent.allowed_tools,
        }
      : EMPTY,
  );
  const queryClient = useQueryClient();
  const clis = useQuery({ queryKey: ["run-clis"], queryFn: api.runClis });
  const prompts = useQuery({ queryKey: ["prompts"], queryFn: api.prompts });
  const noPrompts = prompts.data?.length === 0;
  const chosen = prompts.data?.find((p) => p.id === form.prompt_id);
  const save = useMutation({
    mutationFn: (body: AgentIn) =>
      agent ? api.updateAgent(agent.id, body) : api.createAgent(body),
    meta: { success: agent ? "Agent saved" : "Agent created" },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["agents"] });
      void queryClient.invalidateQueries({ queryKey: ["schedules"] });
      onClose();
    },
  });
  const set = <K extends keyof AgentIn>(key: K, value: AgentIn[K]) =>
    setForm((f) => ({ ...f, [key]: value }));
  const valid = Boolean(form.name.trim() && form.prompt_id > 0 && form.cli);
  const dirty =
    form.name !== (agent?.name ?? "") ||
    form.cli !== (agent?.cli ?? EMPTY.cli) ||
    form.prompt_id !== (agent?.prompt_id ?? EMPTY.prompt_id) ||
    form.model !== (agent?.model ?? EMPTY.model) ||
    form.effort !== (agent?.effort ?? EMPTY.effort) ||
    form.allowed_tools.join("\n") !==
      (agent?.allowed_tools ?? EMPTY.allowed_tools).join("\n");

  return (
    <FormPanel
      overline="Agent"
      icon={<SmartToyOutlined fontSize="small" />}
      title={agent ? `Edit ${agent.name}` : "New agent"}
      onClose={onClose}
      onSubmit={() => save.mutate(form)}
      canSubmit={valid}
      submitting={save.isPending}
      dirty={dirty}
    >
      <TextField
        label="Name"
        value={form.name}
        onChange={(e) => set("name", e.target.value)}
        required
        autoFocus={!agent}
        helperText="How you pick it in Home and Schedules"
      />

      <CardSection title="Prompt">
        <Typography variant="body2" color="text.secondary">
          What the agent does on every run. The instructions of a session or
          schedule come after it.
        </Typography>
        {noPrompts ? (
          <Alert severity="info">
            Create a prompt first, in <Link href="/prompts">Prompts</Link>.
          </Alert>
        ) : (
          <TextField
            select
            label="Prompt"
            value={form.prompt_id || ""}
            onChange={(e) => set("prompt_id", Number(e.target.value))}
            required
          >
            {(prompts.data ?? []).map((p) => (
              <MenuItem key={p.id} value={p.id}>
                {p.name}
              </MenuItem>
            ))}
          </TextField>
        )}
        {chosen && (
          <Box
            sx={{
              border: 1,
              borderColor: "divider",
              borderRadius: 1,
              overflow: "hidden",
            }}
          >
            <Stack
              direction="row"
              spacing={1}
              alignItems="center"
              sx={{ px: 1.5, py: 0.75, bgcolor: "action.hover" }}
            >
              <Typography
                variant="caption"
                color="text.secondary"
                sx={{ flex: 1 }}
              >
                {chosen.used_by.length > 1
                  ? `Shared with ${chosen.used_by.length - 1} more agent${chosen.used_by.length > 2 ? "s" : ""}`
                  : "Preview"}
              </Typography>
              <LinkChip
                href={`/prompts?id=${chosen.id}`}
                label="Edit in Prompts"
              >
                Edit in Prompts
              </LinkChip>
            </Stack>
            <Typography
              variant="body2"
              component="pre"
              aria-label="Prompt preview"
              sx={{
                m: 0,
                p: 1.5,
                maxHeight: 220,
                overflow: "auto",
                whiteSpace: "pre-wrap",
                fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
                fontSize: 12,
              }}
            >
              {chosen.body}
            </Typography>
          </Box>
        )}
      </CardSection>

      <CardSection title="Runs with">
        <TextField
          select
          label="CLI"
          value={form.cli}
          // Model ids and effort levels are per CLI: switching CLI goes back to its defaults.
          // MUI Select fires onChange only when the value actually changes.
          onChange={(e) =>
            setForm((f) => ({ ...f, cli: e.target.value, model: null, effort: null }))
          }
          required
          helperText="Changing it resets model and effort"
        >
          {(clis.data ?? [form.cli]).map((c) => (
            <MenuItem key={c} value={c}>
              {c}
            </MenuItem>
          ))}
        </TextField>
        <Box
          sx={{
            display: "grid",
            gap: 2,
            gridTemplateColumns: {
              xs: "1fr",
              sm: "minmax(0, 2fr) minmax(0, 1fr)",
            },
          }}
        >
          <ModelPicker
            key={form.cli}
            cli={form.cli}
            value={form.model}
            onChange={(model) => set("model", model)}
            helperText={null}
          />
          <EffortPicker
            key={`effort-${form.cli}`}
            cli={form.cli}
            value={form.effort}
            onChange={(effort) => set("effort", effort)}
            helperText={null}
          />
        </Box>
        <Typography variant="caption" color="text.secondary" sx={{ px: 1.75, mt: "3px !important" }}>
          Leave model or effort empty to use the defaults of {form.cli}.
        </Typography>
      </CardSection>

      <CardSection title="Permissions">
        <AllowedToolsPicker
          cli={form.cli}
          value={form.allowed_tools}
          onChange={(tools) => set("allowed_tools", tools)}
        />
      </CardSection>
    </FormPanel>
  );
}
