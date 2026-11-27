"use client";

import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useMemo, type ReactNode } from "react";

import { LocalPath } from "@/components/LocalPath";
import { DataTable, type Column } from "@/ui-kit";
import type { ProjectOut } from "@/lib/api";
import { formatCost, relativeTime, shortPath } from "@/lib/format";
import type { FilterDef } from "@/lib/query";

/** What a project is: a repository's main checkout, a git worktree of it, a workspace folder, or no checkout now. */
const KIND_LABEL: Record<"main" | "worktree" | "workspace" | "none", string> = {
  main: "Main",
  worktree: "Worktree",
  workspace: "Workspace",
  none: "Not a checkout",
};

const kindOf = (p: ProjectOut) => p.kind ?? "none";

function baseName(path: string): string {
  return path.slice(path.lastIndexOf("/") + 1) || path;
}

/**
 * The line under a project's name: whose worktree it is, where it is when another project shares its name, and
 * whether it lies outside the workspace. Empty when the name says it all.
 */
export function projectDetail(p: ProjectOut, sameName: boolean): string {
  const parts: string[] = [];
  if (p.kind === "worktree") parts.push(p.main ? `of ${baseName(p.main)}` : "of an unknown repository");
  if (sameName) parts.push(p.remote ?? shortPath(p.path));
  if (!p.in_workspace) parts.push("outside the workspace");
  return parts.join(" · ");
}

/** A count, muted when zero so the projects with something going on stand out. */
function Count({ n }: { n: number }): ReactNode {
  return n > 0 ? (
    n
  ) : (
    <Typography variant="body2" component="span" color="text.secondary">
      0
    </Typography>
  );
}

/**
 * Projects as a table, in the order given (most recently active first, each main checkout followed by its worktrees). ``onOpen`` opens a
 * project's sessions; ``days`` is the period of the cost.
 */
export function ProjectsTable({
  projects,
  days,
  now,
  onOpen,
  empty,
}: {
  projects: ProjectOut[];
  days: number;
  now?: Date;
  onOpen?: (p: ProjectOut) => void;
  empty?: ReactNode;
}) {
  // The names more than one project has: those rows say where they are.
  const shared = useMemo(() => {
    const seen = new Set<string>();
    const twice = new Set<string>();
    for (const p of projects) (seen.has(p.name) ? twice : seen).add(p.name);
    return twice;
  }, [projects]);

  const columns: Column<ProjectOut>[] = [
    {
      key: "name",
      header: "Project",
      sortValue: (p) => p.name,
      render: (p) => {
        const detail = projectDetail(p, shared.has(p.name));
        return (
          <Stack sx={{ minWidth: 0 }}>
            <Typography variant="body2" fontWeight={600} title={p.path} noWrap>
              <LocalPath path={p.kind ? p.path : null}>{p.name}</LocalPath>
            </Typography>
            {detail && (
              <Typography variant="caption" color="text.secondary" noWrap>
                {detail}
              </Typography>
            )}
          </Stack>
        );
      },
    },
    {
      key: "kind",
      header: "Type",
      nowrap: true,
      sortValue: (p) => KIND_LABEL[kindOf(p)],
      // Filled for a worktree, outlined otherwise, colored for a checkout: the label says which, the rest only
      // helps scanning.
      render: (p) => (
        <Chip
          size="small"
          label={KIND_LABEL[kindOf(p)]}
          variant={p.kind === "worktree" ? "filled" : "outlined"}
          color={p.kind === "main" || p.kind === "worktree" ? "primary" : "default"}
        />
      ),
    },
    {
      key: "branch",
      header: "Branch",
      hideBelow: "sm",
      nowrap: true,
      sortValue: (p) => p.branch,
      render: (p) =>
        p.branch ?? (
          <Typography variant="body2" component="span" color="text.secondary">
            -
          </Typography>
        ),
    },
    {
      key: "running",
      header: "Running",
      align: "right",
      sortValue: (p) => p.running,
      render: (p) => <Count n={p.running} />,
    },
    {
      key: "needs_you",
      header: "Needs you",
      align: "right",
      sortValue: (p) => p.needs_you,
      render: (p) => <Count n={p.needs_you} />,
    },
    {
      key: "sessions",
      header: "Sessions",
      align: "right",
      hideBelow: "sm",
      sortValue: (p) => p.sessions,
      render: (p) => p.sessions,
    },
    {
      key: "last",
      header: "Last activity",
      align: "right",
      nowrap: true,
      sortValue: (p) => p.last_activity,
      render: (p) => relativeTime(p.last_activity, now),
    },
    {
      key: "cost",
      header: `Cost (${String(days)}d)`,
      align: "right",
      hideBelow: "md",
      sortValue: (p) => p.cost,
      render: (p) => formatCost(p.cost),
    },
  ];
  const filters = useMemo<FilterDef<ProjectOut>[]>(
    () => [
      {
        key: "kind",
        label: "Type",
        options: (["main", "worktree", "workspace", "none"] as const)
          .filter((k) => projects.some((p) => kindOf(p) === k))
          .map((k) => ({ value: k, label: KIND_LABEL[k] })),
        match: (p, v) => kindOf(p) === v,
      },
    ],
    [projects],
  );

  return (
    <DataTable
      rows={projects}
      columns={columns}
      rowKey={(p) => p.path}
      searchText={(p) => `${p.name} ${p.path} ${p.branch ?? ""} ${p.remote ?? ""}`}
      searchPlaceholder="Search name, path, branch"
      filters={filters}
      items="projects"
      empty={empty}
      label="Projects"
      onRowClick={onOpen}
      pageSize={25}
    />
  );
}
