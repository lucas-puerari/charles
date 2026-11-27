"use client";

import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import TerminalOutlined from "@mui/icons-material/TerminalOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { Code, Requirement, SettingsCard, readiness } from "@/ui-kit";

export const TERMINAL_KEY = ["terminal"] as const;

const GUIDE = "https://github.com/tmux/tmux/wiki/Installing";

/** Charles' terminal (tmux), which Charles needs to run agents: what it needs and the sessions in it now. */
export function TerminalSettings() {
  const { data, error, refetch, isFetching } = useQuery({ queryKey: TERMINAL_KEY, queryFn: api.terminalStatus });
  if (error) return <Alert severity="error">{error.message}</Alert>;
  if (!data) return null;
  return (
    <SettingsCard
      icon={<TerminalOutlined />}
      title="Terminal"
      subtitle={<>via <Code>tmux</Code></>}
      status={readiness(data.ready)}
      description={
        <>
          Charles needs it: every session it starts runs in a terminal you can answer from the console (pick an
          option, send a message, end it). Start your own with <Code>charles run claude</Code> (or <Code>codex</Code>,
          {" "}<Code>pi</Code>, <Code>opencode</Code>).
        </>
      }
      footerStart={
        <Button
          size="small"
          href={GUIDE}
          target="_blank"
          rel="noopener noreferrer"
          endIcon={<OpenInNewOutlined sx={{ fontSize: 14 }} />}
        >
          Install guide
        </Button>
      }
      footerEnd={<Button size="small" disabled={isFetching} onClick={() => void refetch()}>Check again</Button>}
      checks={
        <>
          <Requirement ok={data.installed}>
            {data.installed
              ? <>tmux installed: <Code>{data.path}</Code></>
              : <>tmux not installed: <Code>brew install tmux</Code></>}
          </Requirement>
          {data.installed && (
            <Requirement ok={data.supported}>
              {data.supported
                ? `${data.version ?? "tmux"} (${data.min_version} or later needed)`
                : `${data.version ?? "Unknown version"}: update to ${data.min_version} or later`}
            </Requirement>
          )}
          {data.installed && (
            <Requirement ok>
              {data.terminals === 1 ? "1 session in the terminal now" : `${data.terminals} sessions in the terminal now`}
            </Requirement>
          )}
        </>
      }
    />
  );
}
