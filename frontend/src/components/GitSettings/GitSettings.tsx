"use client";

import AccountTreeOutlined from "@mui/icons-material/AccountTreeOutlined";
import Alert from "@mui/material/Alert";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { gitState } from "@/lib/setup";
import { Code, Requirement, SettingsCard, stateStatus } from "@/ui-kit";

export const GIT_KEY = ["git"] as const;

const GUIDE = "https://git-scm.com/downloads";

/** git, which runs of a git project need for their own worktree: whether it is installed and recent enough. */
export function GitSettings() {
  const { data, error, refetch, isFetching } = useQuery({ queryKey: GIT_KEY, queryFn: api.gitStatus });
  if (error) return <Alert severity="error">{error.message}</Alert>;
  if (!data) return null;
  return (
    <SettingsCard
      id="git"
      icon={<AccountTreeOutlined />}
      title="Git"
      subtitle={<>via <Code>git</Code></>}
      status={stateStatus(gitState(data))}
      description={
        <>
          Every session Charles starts in a git project works in its own worktree and branch
          (<Code>charles/run-&lt;id&gt;</Code>), so it never touches your checkout. Without git, those sessions fail
          to start.
        </>
      }
      guide={GUIDE}
      onCheck={() => void refetch()}
      checking={isFetching}
      checks={
        <>
          <Requirement ok={data.installed} detail={data.installed ? data.path : undefined}>
            {data.installed
              ? "git installed"
              : <>git not installed: <Code>xcode-select --install</Code> or <Code>brew install git</Code></>}
          </Requirement>
          {data.installed && (
            <Requirement ok={data.supported}>
              {data.supported
                ? `${data.version ?? "git"} (${data.min_version} or later needed)`
                : `${data.version ?? "Unknown version"}: update to ${data.min_version} or later`}
            </Requirement>
          )}
        </>
      }
    />
  );
}
