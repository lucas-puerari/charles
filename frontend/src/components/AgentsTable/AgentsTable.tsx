"use client";

import Typography from "@mui/material/Typography";
import { useMemo, type ReactNode } from "react";

import { DataTable, LinkChip, type Column } from "@/ui-kit";
import { RowActions } from "@/ui-kit";
import type { AgentOut } from "@/lib/api";
import { modelName } from "@/lib/format";
import { optionsFrom, type FilterDef } from "@/lib/query";

export function AgentsTable({
  agents,
  onEdit,
  onDelete,
  actions,
}: {
  agents: AgentOut[];
  onEdit: (a: AgentOut) => void;
  onDelete: (a: AgentOut) => void;
  /** The page's main actions (New ...), on the right of the search and filters. */
  actions?: ReactNode;
}) {
  const columns: Column<AgentOut>[] = [
    {
      key: "name",
      header: "Agent",
      // The name always stays on one line; the column is as wide as the longest one.
      nowrap: true,
      sortValue: (a) => a.name,
      render: (a) => (
        <Typography variant="body2" sx={{ fontWeight: 600 }}>
          {a.name}
        </Typography>
      ),
    },
    {
      key: "prompt",
      nowrap: true,
      header: "Prompt",
      sortValue: (a) => a.prompt_name,
      render: (a) => (
        <LinkChip
          href={`/prompts?id=${a.prompt_id}`}
          label={`Open prompt ${a.prompt_name}`}
        >
          {a.prompt_name}
        </LinkChip>
      ),
    },
    {
      key: "cli",
      nowrap: true,
      header: "CLI",
      sortValue: (a) => a.cli,
      render: (a) => a.cli,
    },
    {
      key: "model",
      nowrap: true,
      header: "Model",
      hideBelow: "sm",
      sortValue: (a) => a.model,
      render: (a) =>
        a.model ? (
          <span title={a.model}>{modelName(a.model)}</span>
        ) : (
          <Typography variant="body2" component="span" sx={{ color: "text.secondary" }}>
            Default
          </Typography>
        ),
    },
    {
      key: "effort",
      nowrap: true,
      header: "Effort",
      hideBelow: "md",
      sortValue: (a) => a.effort,
      render: (a) =>
        a.effort ?? (
          <Typography variant="body2" component="span" sx={{ color: "text.secondary" }}>
            Default
          </Typography>
        ),
    },
  ];
  const filters = useMemo<FilterDef<AgentOut>[]>(
    () => [
      {
        key: "cli",
        label: "CLI",
        options: optionsFrom(agents, (a) => a.cli),
        match: (a, v) => a.cli === v,
      },
      {
        key: "prompt",
        label: "Prompt",
        options: optionsFrom(agents, (a) => a.prompt_name),
        match: (a, v) => a.prompt_name === v,
      },
    ],
    [agents],
  );

  return (
    <DataTable
      toolbar={actions}
      label="Agents"
      rows={agents}
      columns={columns}
      rowKey={(a) => a.id}
      searchText={(a) =>
        `${a.name} ${a.prompt_name} ${a.cli} ${a.model ?? ""} ${a.effort ?? ""}`
      }
      searchPlaceholder="Search agents"
      filters={filters}
      initialSort={{ key: "name", dir: "asc" }}
      items="agents"
      onRowClick={onEdit}
      rowActions={(a) => (
        <RowActions
          what={a.name}
          onEdit={() => onEdit(a)}
          onDelete={() => onDelete(a)}
        />
      )}
    />
  );
}
