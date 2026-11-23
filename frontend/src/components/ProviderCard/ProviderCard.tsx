"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import FormControlLabel from "@mui/material/FormControlLabel";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { CardSection, Code, Requirement, SettingsCard, readiness, type CardStatus } from "@/ui-kit";
import { api, type ProviderOut, type ProviderPatch } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import { providerTitle } from "@/lib/items";

import { BrandIcon } from "@/components/BrandIcon";
import { NotionDocsSettings } from "@/components/NotionDocsSettings";
import { NotionSettings } from "@/components/NotionSettings";

const POLL_CHOICES = [60, 120, 300, 600, 900, 1800, 3600];

/** What the provider's workspace is set to (a host, a database, a page), or null when it is not chosen yet. */
export function workspaceOf(p: ProviderOut): string | null {
  return p.workspace;
}

type SettingsForm = (props: { provider: ProviderOut; onSave: (config: Record<string, unknown>) => void }) => ReactNode;

/** Providers whose settings need pickers of their own; the others are set with the generic fields below. */
const SETTINGS: Record<string, SettingsForm> = {
  notion_tasks: NotionSettings,
  notion_docs: NotionDocsSettings,
};

/** Who opens dependency updates on a code host, comma separated (empty: Renovate and Dependabot). */
function BotAuthors({ provider, onSave }: { provider: ProviderOut; onSave: (config: Record<string, unknown>) => void }) {
  const raw = provider.config.bot_authors;
  const saved = Array.isArray(raw) ? raw.join(", ") : typeof raw === "string" ? raw : "";
  return (
    <TextField
      size="small"
      fullWidth
      label="Dependency bots"
      placeholder="renovate, dependabot"
      helperText="Authors whose merge or pull requests go under Opened by bots"
      defaultValue={saved}
      key={saved}
      onBlur={(e) => {
        if (e.target.value.trim() !== saved) onSave({ bot_authors: e.target.value.trim() });
      }}
    />
  );
}

/** Providers whose dependency updates Charles can rebase and merge on its own (``app/bots.py``: GitLab). */
const AUTOPILOT = new Set(["gitlab"]);

/** Let Charles rebase dependency updates and merge them once their pipeline passes, as you. */
function AutoMergeBots({ provider, onSave }: { provider: ProviderOut; onSave: (config: Record<string, unknown>) => void }) {
  return (
    <Stack spacing={0.25}>
      <FormControlLabel
        control={
          <Switch
            checked={provider.config.auto_merge_bots === true}
            onChange={(e) => onSave({ auto_merge_bots: e.target.checked })}
          />
        }
        label="Rebase and merge dependency updates on their own"
      />
      <Typography variant="caption" color="text.secondary">
        After each sync, as you: a rebase when one is behind, a merge once its pipeline passed. Only updates by
        an access-token bot or exactly one of the bots above. With conflicts it asks Renovate to recreate the branch; a failed pipeline waits for you.
      </Typography>
    </Stack>
  );
}

/**
 * Whether the provider is set up; the switch says whether it is on. Ready when it syncs, or when it is off
 * and could be turned on; turned on without syncing means something is still missing.
 */
export function providerStatus(p: ProviderOut, canTurnOn: boolean): CardStatus {
  return readiness(p.active || (!p.enabled && canTurnOn));
}

export function ProviderCard({ p }: { p: ProviderOut }) {
  const queryClient = useQueryClient();
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["providers"] });
    void queryClient.invalidateQueries({ queryKey: ["inbox"] });
  };
  const update = useMutation({
    mutationFn: (body: ProviderPatch) => api.updateProvider(p.kind, body),
    meta: { success: `${p.name} saved` },
    onSuccess: refresh,
  });
  // Check and sync answer even when they fail: the card then shows the CLI's or the sync's error.
  const check = useMutation({
    mutationFn: () => api.checkProvider(p.kind),
    meta: { success: (data) => ((data as ProviderOut).cli_status.error ? null : `${p.name} checked`) },
    onSuccess: refresh,
  });
  const sync = useMutation({
    mutationFn: () => api.syncProvider(p.kind),
    meta: { success: (data) => ((data as ProviderOut).last_error ? null : `${p.name} synced`) },
    onSuccess: refresh,
  });
  const st = p.cli_status;
  const cliReady = st.installed && st.authenticated;
  const canTurnOn = cliReady && !p.config_problem;
  const title = providerTitle(p);
  const workspace = workspaceOf(p);
  const Settings = SETTINGS[p.kind];
  const pollChoices = POLL_CHOICES.includes(p.poll_seconds)
    ? POLL_CHOICES
    : [...POLL_CHOICES, p.poll_seconds].sort((a, b) => a - b);

  return (
    <SettingsCard
      icon={<BrandIcon kind={p.brand} size={22} />}
      // The section heading already names the function (Code, Tasks, Documentation): the card names the service.
      title={p.name}
      label={title}
      subtitle={
        <>
          via <Code>{p.cli}</Code>
        </>
      }
      status={providerStatus(p, canTurnOn)}
      toggle={{
        checked: p.enabled,
        onChange: (enabled) => update.mutate({ enabled }),
        label: `Activate ${title}`,
        disabled: update.isPending || (!p.enabled && !canTurnOn),
        hint: cliReady ? (p.config_problem ?? undefined) : `Install ${p.cli} and log in first`,
      }}
      description={p.description}
      checks={
        <>
          <Requirement ok={st.installed}>
            {st.installed ? (
              <>CLI installed{st.version ? ` (${st.version})` : ""}</>
            ) : (
              <>
                <Code>{p.cli}</Code> not installed:{" "}
                {p.install_hint.startsWith("brew") ? <Code>{p.install_hint}</Code> : p.install_hint}
              </>
            )}
          </Requirement>
          <Requirement ok={st.authenticated}>
            {st.authenticated ? (
              <>Logged in as {st.account}</>
            ) : (
              <>
                Not logged in: run <Code>{p.login_hint}</Code>
                {st.error && st.installed && (
                  <Typography variant="caption" color="text.secondary" display="block">
                    {st.error}
                  </Typography>
                )}
              </>
            )}
          </Requirement>
          <Requirement ok={!p.config_problem && workspace !== null}>
            {p.config_problem ?? (workspace ? `Workspace: ${workspace}` : "Choose the workspace")}
          </Requirement>
        </>
      }
      footerStart={
        p.active && (
          <Typography variant="caption" color="text.secondary">
            {p.open_items} open · {relativeTime(p.last_sync_at)}
          </Typography>
        )
      }
      footerEnd={
        <>
          {p.active ? (
            <Button size="small" onClick={() => sync.mutate()} loading={sync.isPending}>
              Sync now
            </Button>
          ) : (
            <Button size="small" onClick={() => check.mutate()} loading={check.isPending}>
              Check again
            </Button>
          )}
        </>
      }
    >
      {cliReady && (
        <CardSection title="Workspace">
          {st.hosts.length > 0 && (
            <TextField
              select
              size="small"
              fullWidth
              label={`${p.name} host`}
              value={p.config.host ?? workspaceOf(p) ?? st.hosts[0]}
              onChange={(e) => update.mutate({ config: { host: e.target.value } })}
            >
              {st.hosts.map((h) => (
                <MenuItem key={h} value={h}>
                  {h}
                </MenuItem>
              ))}
            </TextField>
          )}
          {Settings && <Settings provider={p} onSave={(config) => update.mutate({ config })} />}
          {p.category === "code_host" && <BotAuthors provider={p} onSave={(config) => update.mutate({ config })} />}
          {AUTOPILOT.has(p.kind) && <AutoMergeBots provider={p} onSave={(config) => update.mutate({ config })} />}
        </CardSection>
      )}
      <CardSection title="Sync">
        <TextField
          select
          size="small"
          fullWidth
          label="Check every"
          value={p.poll_seconds}
          onChange={(e) => update.mutate({ poll_seconds: Number(e.target.value) })}
        >
          {pollChoices.map((sec) => (
            <MenuItem key={sec} value={sec}>
              {sec % 60 === 0 ? `${sec / 60} min` : `${sec} s`}
            </MenuItem>
          ))}
        </TextField>
        <Typography variant="caption" color="text.secondary">
          Rate limit: {p.rate_limit ? `${p.rate_used} of ${p.rate_limit} calls used` : "off"} · set with{" "}
          <Code>{p.rate_env}</Code>
        </Typography>
      </CardSection>
      {p.active && p.last_error && (
        <Alert severity="warning" sx={{ mt: 2 }}>
          {p.last_error}
        </Alert>
      )}
    </SettingsCard>
  );
}
