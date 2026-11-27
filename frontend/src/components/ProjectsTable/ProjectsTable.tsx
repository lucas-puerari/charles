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
 * Projects of one kind as a table, in the order given (most recently active first). ``onOpen`` opens a project's
 * sessions; ``days`` is the period of the cost. ``folders``: the rows are folders that are no checkout (a workspace
 * folder, a moved one), so the table says which instead of a branch.
 */
export function ProjectsTable({
  projects,
  days,
  items,
  now,
  onOpen,
  empty,
  folders = false,
}: {
  projects: ProjectOut[];
  days: number;
  /** What the rows are, plural and lowercase ("worktrees"): the table's name and its empty row. */
  items: string;
  now?: Date;
  onOpen?: (p: ProjectOut) => void;
  empty?: ReactNode;
  folders?: boolean;
}) {
  // The names more than one project has: those rows say where they are.
  const shared = useMemo(() => {
    const seen = new Set<string>();
    const twice = new Set<string>();
    for (const p of projects) (seen.has(p.name) ? twice : seen).add(p.name);
    return twice;
  }, [projects]);

  const kindColumn: Column<ProjectOut> = {
    key: "kind",
    header: "Type",
    nowrap: true,
    sortValue: (p) => KIND_LABEL[kindOf(p)],
    render: (p) => <Chip size="small" variant="outlined" label={KIND_LABEL[kindOf(p)]} />,
  };
  const branchColumn: Column<ProjectOut> = {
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
  };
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
    folders ? kindColumn : branchColumn,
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
  // The Type filter, among folders of more than one type only.
  const filters = useMemo<FilterDef<ProjectOut>[]>(() => {
    const options = (["workspace", "none"] as const)
      .filter((k) => projects.some((p) => kindOf(p) === k))
      .map((k) => ({ value: k, label: KIND_LABEL[k] }));
    return folders && options.length > 1
      ? [{ key: "kind", label: "Type", options, match: (p, v) => kindOf(p) === v }]
      : [];
  }, [projects, folders]);

  return (
    <DataTable
      rows={projects}
      columns={columns}
      rowKey={(p) => p.path}
      searchText={(p) => `${p.name} ${p.path} ${p.branch ?? ""} ${p.remote ?? ""}`}
      searchPlaceholder={folders ? "Search name, path" : "Search name, path, branch"}
      filters={filters}
      items={items}
      empty={empty}
      label={items.charAt(0).toUpperCase() + items.slice(1)}
      onRowClick={onOpen}
      pageSize={25}
    />
  );
}
