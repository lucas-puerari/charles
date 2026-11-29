"use client";

import TerminalOutlined from "@mui/icons-material/TerminalOutlined";
import Alert from "@mui/material/Alert";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { terminalState } from "@/lib/setup";
import { Code, Requirement, SettingsCard, stateStatus } from "@/ui-kit";

export const TERMINAL_KEY = ["terminal"] as const;

const GUIDE = "https://github.com/tmux/tmux/wiki/Installing";

/** Charles' terminal (tmux), which Charles needs to run agents: what it needs and the sessions in it now. */
export function TerminalSettings() {
  const { data, error, refetch, isFetching } = useQuery({ queryKey: TERMINAL_KEY, queryFn: api.terminalStatus });
  if (error) return <Alert severity="error">{error.message}</Alert>;
  if (!data) return null;
  return (
    <SettingsCard
      id="terminal"
      icon={<TerminalOutlined />}
      title="Terminal"
      subtitle={<>via <Code>tmux</Code></>}
      status={stateStatus(terminalState(data))}
      description={
        <>
          Charles needs it: every session it starts runs in a terminal you can answer from the console (pick an
          option, send a message, end it). Start your own with <Code>charles run claude</Code> (or <Code>codex</Code>,
          {" "}<Code>pi</Code>, <Code>opencode</Code>).
        </>
      }
      guide={GUIDE}
      onCheck={() => void refetch()}
      checking={isFetching}
      checks={
        <>
          <Requirement ok={data.installed} detail={data.installed ? data.path : undefined}>
            {data.installed ? "tmux installed" : <>tmux not installed: <Code>brew install tmux</Code></>}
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
