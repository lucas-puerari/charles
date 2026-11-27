"use client";

import Alert from "@mui/material/Alert";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import { useQuery } from "@tanstack/react-query";
import NextLink from "next/link";
import { useRouter } from "next/navigation";

import { ProjectsTable } from "@/components/ProjectsTable";
import { Section } from "@/ui-kit";
import { api, type ProjectOut } from "@/lib/api";
import { sessionsUrl } from "@/lib/urls";

// Repositories (main checkouts), their worktrees, then the other folders sessions ran in: one table each.
// The cost column covers Analytics' default period, so the two pages show the same figure.
const DAYS = 30;

export default function ProjectsPage() {
  const router = useRouter();
  const { data, error } = useQuery({
    queryKey: ["projects", DAYS],
    queryFn: () => api.projects(DAYS),
  });

  const open = (p: ProjectOut) => router.push(sessionsUrl(null, p.path));
  const repos = data?.filter((p) => p.kind === "main") ?? [];
  const worktrees = data?.filter((p) => p.kind === "worktree") ?? [];
  const folders = data?.filter((p) => p.kind !== "main" && p.kind !== "worktree") ?? [];

  return (
    <Stack spacing={3}>
      {error && <Alert severity="error">{error.message}</Alert>}
      {data && (
        <Section title="Repositories" count={repos.length}>
          <ProjectsTable
            projects={repos}
            days={DAYS}
            items="repositories"
            onOpen={open}
            empty={
              <>
                No repositories yet. Add the folders holding them in{" "}
                <Link component={NextLink} href="/preferences">
                  Preferences
                </Link>
                , Workspace.
              </>
            }
          />
        </Section>
      )}
      {worktrees.length > 0 && (
        <Section title="Worktrees" count={worktrees.length}>
          <ProjectsTable projects={worktrees} days={DAYS} items="worktrees" onOpen={open} />
        </Section>
      )}
      {folders.length > 0 && (
        <Section title="Other folders" count={folders.length}>
          <ProjectsTable projects={folders} days={DAYS} items="folders" onOpen={open} folders />
        </Section>
      )}
    </Stack>
  );
}
