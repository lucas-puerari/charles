"use client";

import AccountTreeOutlined from "@mui/icons-material/AccountTreeOutlined";
import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { Code, Requirement, SettingsCard, readiness } from "@/ui-kit";

export const GIT_KEY = ["git"] as const;

const GUIDE = "https://git-scm.com/downloads";

/** git, which runs of a git project need for their own worktree: whether it is installed and recent enough. */
export function GitSettings() {
  const { data, error, refetch, isFetching } = useQuery({ queryKey: GIT_KEY, queryFn: api.gitStatus });
  if (error) return <Alert severity="error">{error.message}</Alert>;
  if (!data) return null;
  return (
    <SettingsCard
      icon={<AccountTreeOutlined />}
      title="Git"
      subtitle={<>via <Code>git</Code></>}
      status={readiness(data.ready)}
      description={
        <>
          Every session Charles starts in a git project works in its own worktree and branch
          (<Code>charles/run-&lt;id&gt;</Code>), so it never touches your checkout. Without git, those sessions fail
          to start.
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
              ? <>git installed: <Code>{data.path}</Code></>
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
