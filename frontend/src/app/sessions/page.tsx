"use client";

import Alert from "@mui/material/Alert";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { Section } from "@/ui-kit";
import { ConversationDrawer } from "@/components/Conversation";
import { SessionsTable } from "@/components/SessionsTable";
import { PageActions } from "@/components/Shell";
import { api } from "@/lib/api";
import { shortPath } from "@/lib/format";
import { sessionsUrl } from "@/lib/urls";

// The most the API returns in one page; the Recent table searches and filters within them.
const HISTORY = 200;

function SessionsPage() {
  const router = useRouter();
  const params = useSearchParams();
  const openId = Number(params.get("session")) || null;
  // ?schedule=ID (the Runs link of a schedule) starts the history filtered to that schedule's runs.
  const scheduleId = params.get("schedule");
  // ?project=PATH (a row of Projects) lists that repository's sessions only, its runs' worktrees included.
  const project = params.get("project");
  const { data, error } = useQuery({
    queryKey: ["sessions", "recent", project],
    queryFn: () => api.sessions({ limit: HISTORY, project: project ?? undefined }),
  });
  const schedules = useQuery({
    queryKey: ["schedules"],
    queryFn: api.schedules,
  });
  const sessions = data?.items ?? [];
  const running = sessions.filter((s) => s.activity !== "offline");
  const recent = sessions.filter((s) => s.activity === "offline");
  const listed = sessions.find((s) => s.id === openId) ?? null;
  // A linked session can sit outside the loaded page (old, or never active): fetch it by id.
  const linked = useQuery({
    queryKey: ["sessions", "one", openId],
    queryFn: () => api.session(Number(openId)),
    enabled: openId !== null && data !== undefined && listed === null,
  });
  const open = listed ?? linked.data ?? null;
  // The open conversation lives in the URL, so it can be linked and survives a reload.
  const show = (id: number | null) => router.replace(sessionsUrl(id, project));

  return (
    <Stack spacing={3}>
      {project && (
        <PageActions>
          <Chip
            label={`Project: ${shortPath(project)}`}
            title={project}
            onDelete={() => router.replace(sessionsUrl(openId))}
          />
        </PageActions>
      )}
      {error && <Alert severity="error">{error.message}</Alert>}
      {linked.error && (
        <Alert severity="error">
          Session {openId}: {linked.error.message}
        </Alert>
      )}
      <Section title="Running now" count={running.length}>
        <SessionsTable
          sessions={running}
          items="running sessions"
          empty={
            project
              ? `No running sessions in ${shortPath(project)}.`
              : "No running sessions. Sessions you start with charles run or from a task appear here."
          }
          onOpen={(s) => show(s.id)}
          openId={openId}
        />
      </Section>
      <Section title="Recent sessions">
        <SessionsTable
          key={scheduleId ?? "all"}
          sessions={recent}
          items="past sessions"
          empty={project ? `No past sessions in ${shortPath(project)}.` : undefined}
          byProject={!project}
          searchable
          schedules={schedules.data}
          initialFilters={scheduleId ? { schedule: scheduleId } : undefined}
          onOpen={(s) => show(s.id)}
          openId={openId}
        />
      </Section>
      {open && (
        <ConversationDrawer
          key={open.id}
          session={open}
          onClose={() => show(null)}
        />
      )}
    </Stack>
  );
}

export default function Page() {
  return (
    <Suspense>
      <SessionsPage />
    </Suspense>
  );
}
