"use client";

import Alert from "@mui/material/Alert";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import { useQuery } from "@tanstack/react-query";
import NextLink from "next/link";
import { useRouter } from "next/navigation";

import { ProjectsTable } from "@/components/ProjectsTable";
import { api } from "@/lib/api";
import { sessionsUrl } from "@/lib/urls";
import { ENTRY_POINT_URL } from "@/lib/setup";

// The cost column covers Analytics' default period, so the two pages show the same figure.
const DAYS = 30;

export default function ProjectsPage() {
  const router = useRouter();
  const { data, error } = useQuery({
    queryKey: ["projects", DAYS],
    queryFn: () => api.projects(DAYS),
  });

  return (
    <Stack spacing={2}>
      {error && <Alert severity="error">{error.message}</Alert>}
      {data && (
        <ProjectsTable
          projects={data}
          days={DAYS}
          onOpen={(p) => router.push(sessionsUrl(null, p.path))}
          empty={
            <>
              No projects yet. Add the folders holding your repositories in{" "}
              <Link component={NextLink} href={ENTRY_POINT_URL}>
                Integrations, Entry point
              </Link>
              .
            </>
          }
        />
      )}
    </Stack>
  );
}
