"use client";

import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Code, Requirement, SettingsCard, readiness } from "@/ui-kit";
import { BrandIcon } from "@/components/BrandIcon";
import { api, type AgentCliStatus } from "@/lib/api";

const NAMES: Record<string, string> = { claude: "Claude Code", codex: "Codex", opencode: "opencode", pi: "pi" };

/** Official guides to install and sign in to each CLI. */
const DOCS: Record<string, string> = {
  claude: "https://code.claude.com/docs/en/setup",
  codex: "https://learn.chatgpt.com/docs/developer-commands?surface=cli",
  opencode: "https://opencode.ai/docs",
  pi: "https://github.com/badlogic/pi-mono/tree/main/packages/coding-agent",
};

const STATUS_KEY = ["run-cli-status"] as const;

/**
 * The agent CLIs Charles works with: each can be turned off (its sessions are never read, it is never started),
 * and one turned on shows its local installation and credential checks.
 */
export function AgentCliCards() {
  const queryClient = useQueryClient();
  const { data, error, refetch, isFetching } = useQuery({
    queryKey: STATUS_KEY, queryFn: api.runCliStatus, refetchInterval: false,
  });
  const toggle = useMutation({
    mutationFn: ({ cli, enabled }: { cli: string; enabled: boolean }) => api.setCliEnabled(cli, enabled),
    meta: {
      success: (_data, v) => {
        const { cli, enabled } = v as { cli: string; enabled: boolean };
        return `${cli} ${enabled ? "turned on" : "turned off"}`;
      },
    },
    onSuccess: (statuses) => {
      queryClient.setQueryData<AgentCliStatus[]>(STATUS_KEY, statuses);
      // What can be started changed: the start dialogs and pickers read it again.
      void queryClient.invalidateQueries({ queryKey: ["run-clis"] });
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  if (error) return <Alert severity="error">{error.message}</Alert>;
  return (
    <>
      {(data ?? []).map((item) => {
        const docs = DOCS[item.cli];
        return (
        <SettingsCard
          key={item.cli}
          icon={<BrandIcon kind={item.cli} size={24} />}
          title={NAMES[item.cli] ?? item.cli}
          subtitle={<>via <Code>{item.cli}</Code></>}
          status={item.enabled ? readiness(item.installed && item.configured) : { label: "Off", tone: "default" }}
          toggle={{
            checked: item.enabled,
            onChange: (enabled) => toggle.mutate({ cli: item.cli, enabled }),
            label: `Use ${NAMES[item.cli] ?? item.cli}`,
            disabled: toggle.isPending,
          }}
          description={
            item.enabled
              ? "Agent CLI for running sessions in your workspace."
              : "Turned off: Charles never reads its sessions nor starts it."
          }
          footerStart={docs && (
            <Button
              size="small"
              href={docs}
              target="_blank"
              rel="noopener noreferrer"
              endIcon={<OpenInNewOutlined sx={{ fontSize: 14 }} />}
            >
              Setup guide
            </Button>
          )}
          footerEnd={<Button size="small" disabled={isFetching} onClick={() => void refetch()}>Check again</Button>}
          checks={item.enabled && (
            <>
              <Requirement ok={item.installed}>
                {item.installed
                  ? <>CLI installed: <Code>{item.path}</Code></>
                  : <><Code>{item.cli}</Code> not installed: put it on the server PATH</>}
              </Requirement>
              <Requirement ok={item.configured}>
                {item.configured
                  ? "Credentials found"
                  : <>No credentials found: sign in with <Code>{item.cli}</Code> or set an API key</>}
              </Requirement>
            </>
          )}
        />
        );
      })}
    </>
  );
}
