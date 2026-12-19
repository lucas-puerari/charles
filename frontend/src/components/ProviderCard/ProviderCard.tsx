"use client";

import InfoOutlined from "@mui/icons-material/InfoOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import FormControlLabel from "@mui/material/FormControlLabel";
import LinearProgress from "@mui/material/LinearProgress";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { CardSection, Code, Requirement, SettingsCard, stateStatus } from "@/ui-kit";
import { api, type ProviderOut, type ProviderPatch } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import { providerTitle } from "@/lib/items";
import { providerState } from "@/lib/setup";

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
      helperText="Comma separated; empty: Renovate and Dependabot. Their requests go under Opened by bots"
      defaultValue={saved}
      key={saved}
      onBlur={(e) => {
        if (e.target.value.trim() !== saved) onSave({ bot_authors: e.target.value.trim() });
      }}
    />
  );
}

/** Providers whose dependency updates Charles can handle on its own (``app/bots.py``: GitLab). */
const AUTOPILOT = new Set(["gitlab"]);

/** Let Charles close major updates, rebase, fix or drop failing ones, and merge them once green, as you. */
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
        label="Handle dependency updates on their own"
      />
      <Typography variant="caption" component="div" sx={{ color: "text.secondary" }}>
        As you, after each sync: close majors, rebase when behind, fix or drop a failing one, merge once green.{" "}
        <Tooltip title="Only updates by an access-token bot or exactly one of the bots above. With conflicts it asks Renovate to recreate the branch. A failed pipeline starts an agent run (needs a clone in the workspace): it retries an infrastructure failure, closes an update with breaking changes, or fixes it on the branch.">
          <InfoOutlined tabIndex={0} aria-label="Which updates, and what happens on conflicts" sx={{ fontSize: 14, verticalAlign: "text-bottom", cursor: "help" }} />
        </Tooltip>
      </Typography>
    </Stack>
  );
}

/** What each category's open items are, for the footer: "1 open thread", "3 open threads". */
const OPEN_NOUN: Record<string, string> = { docs: "thread", tasks: "task" };

/** "3 open threads": the provider's open items, named for its category. */
export function openItems(p: ProviderOut): string {
  const noun = OPEN_NOUN[p.category] ?? "item";
  return `${p.open_items} open ${noun}${p.open_items === 1 ? "" : "s"}`;
}

/** The workspace fields in one line, shown while they are folded away: what the provider reads, and how. */
export function workspaceSummary(p: ProviderOut): string {
  const parts: (string | null)[] = [p.workspace];
  if (p.category === "tasks") {
    const statuses = Array.isArray(p.config.statuses) ? p.config.statuses.length : 0;
    parts.push(statuses ? `${statuses} ${statuses === 1 ? "status" : "statuses"} followed` : null);
  }
  if (p.category === "code_host") {
    const raw = p.config.bot_authors;
    const bots = Array.isArray(raw) ? raw.join(", ") : typeof raw === "string" ? raw : "";
    parts.push(`bots: ${bots || "Renovate, Dependabot"}`);
    if (p.config.auto_merge_bots === true) parts.push("updates handled on their own");
  }
  return parts.filter(Boolean).join(" · ");
}

/** How much of its call budget the provider used: a bar, and the variable that sets it on hover. */
function RateLimit({ p }: { p: ProviderOut }) {
  const limit = p.rate_limit ? Number.parseInt(p.rate_limit, 10) : NaN;
  const share = Number.isFinite(limit) && limit > 0 ? Math.min(100, (p.rate_used / limit) * 100) : null;
  return (
    <Tooltip title={<>Set with {p.rate_env}</>}>
      <Stack spacing={0.5} tabIndex={0} aria-label={`Rate limit, set with ${p.rate_env}`}>
        {share !== null && (
          <LinearProgress
            variant="determinate"
            value={share}
            color={share >= 80 ? "warning" : "primary"}
            aria-label="Calls used"
            sx={{ height: 4, borderRadius: 2 }}
          />
        )}
        <Typography variant="caption" sx={{ color: "text.secondary" }}>
          {p.rate_limit ? `${p.rate_used} of ${p.rate_limit} calls used` : "No rate limit"}
        </Typography>
      </Stack>
    </Tooltip>
  );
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
  // Set and valid, the workspace fields fold behind one line: they are set once, then rarely touched.
  const configured = !p.config_problem && workspace !== null;
  const Settings = SETTINGS[p.kind];
  const pollChoices = POLL_CHOICES.includes(p.poll_seconds)
    ? POLL_CHOICES
    : [...POLL_CHOICES, p.poll_seconds].sort((a, b) => a - b);

  return (
    <SettingsCard
      id={p.kind}
      icon={<BrandIcon kind={p.brand} size={22} />}
      // The section heading already names the function (Code, Tasks, Documentation): the card names the service.
      title={p.name}
      label={title}
      subtitle={
        <>
          via <Code>{p.cli}</Code>
        </>
      }
      status={stateStatus(providerState(p))}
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
          <Requirement ok={st.installed} detail={st.installed ? st.path : undefined}>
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
                  <Typography
                    variant="caption"
                    sx={{ color: "text.secondary", display: "block" }}>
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
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            {openItems(p)} ·{" "}
            {p.last_sync_at ? `synced ${relativeTime(p.last_sync_at)}` : "not synced yet"}
          </Typography>
        )
      }
      footerEnd={
        p.active && (
          <Button size="small" onClick={() => sync.mutate()} loading={sync.isPending}>
            Sync now
          </Button>
        )
      }
      onCheck={p.active ? undefined : () => check.mutate()}
      checking={check.isPending}
    >
      {cliReady && (
        <CardSection title="Workspace" summary={configured ? workspaceSummary(p) : undefined}>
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
        <RateLimit p={p} />
      </CardSection>
      {p.active && p.last_error && (
        <Alert severity="warning" sx={{ mt: 2 }}>
          {p.last_error}
        </Alert>
      )}
    </SettingsCard>
  );
}
