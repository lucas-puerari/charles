"use client";

import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useMemo, type ReactNode } from "react";

import { DataTable, type Column } from "@/ui-kit";
import { RowActions } from "@/ui-kit";
import type { PromptOut } from "@/lib/api";
import { useItemKindLabel } from "@/lib/items";
import { relativeTime } from "@/lib/format";
import type { FilterDef } from "@/lib/query";

/** First non-empty line of the prompt, without markdown heading marks. */
function firstLine(body: string): string {
  const line = body.split("\n").find((l) => l.trim()) ?? "";
  return line.replace(/^#+\s*/, "").trim();
}

/** Agent: an agent's standing instructions, before each run. Session: the start of a session from an inbox item. */
export function promptType(p: PromptOut): "Agent" | "Session" | "Shared" {
  if (p.use_for) return "Session";
  return includers(p).length && !p.used_by.length ? "Shared" : "Agent";
}

/** The prompts that include ``p``; none when the platform does not say (one older than the console). */
const includers = (p: PromptOut): string[] => p.included_by ?? [];

/** Whether anything uses the prompt: an agent, an inbox item kind, or a prompt that includes it. */
const isUsed = (p: PromptOut) => p.used_by.length > 0 || p.use_for !== null || includers(p).length > 0;

const TYPE_HINT = {
  Agent: "An agent's instructions: they go before every run of the agents that use it",
  Session: "The instructions a session starts with, from this kind of inbox item",
  Shared: "Rules written once and included in other prompts with {{> its name}}",
};

export function PromptsTable({
  prompts,
  onEdit,
  onDelete,
  actions,
}: {
  prompts: PromptOut[];
  onEdit: (p: PromptOut) => void;
  onDelete: (p: PromptOut) => void;
  /** The page's main actions (New ...), on the right of the search and filters. */
  actions?: ReactNode;
}) {
  const kindLabel = useItemKindLabel();
  const columns: Column<PromptOut>[] = [
    {
      key: "name",
      header: "Prompt",
      nowrap: true,
      sortValue: (p) => p.name,
      render: (p) => (
        <Typography variant="body2" sx={{ fontWeight: 600 }}>
          {p.name}
        </Typography>
      ),
    },
    {
      key: "type",
      header: "Type",
      nowrap: true,
      sortValue: (p) => promptType(p),
      render: (p) => (
        <Typography variant="body2" component="span" title={TYPE_HINT[promptType(p)]} sx={{ color: "text.secondary" }}>
          {promptType(p)}
        </Typography>
      ),
    },
    {
      key: "version",
      header: "Version",
      nowrap: true,
      sortValue: (p) => p.version,
      render: (p) => `v${p.version}`,
    },
    {
      key: "text",
      header: "Text",
      grow: true,
      hideBelow: "md",
      render: (p) => (
        <Typography variant="body2" component="span" title={firstLine(p.body)} sx={{ color: "text.secondary" }}>
          {firstLine(p.body)}
        </Typography>
      ),
    },
    {
      key: "used_by",
      header: "Used by",
      nowrap: true,
      sortValue: (p) => p.used_by.length + (p.use_for ? 1 : 0) + includers(p).length,
      render: (p) =>
        isUsed(p) ? (
          <Stack direction="row" spacing={0.5} useFlexGap sx={{ flexWrap: "wrap" }}>
            {p.used_by.map((name) => (
              <Chip key={name} label={name} size="small" variant="outlined" />
            ))}
            {p.use_for && <Chip label={kindLabel(p.use_for)} size="small" variant="outlined" color="primary" />}
            {includers(p).length > 0 && (
              <Chip
                label={`In ${includers(p).length} ${includers(p).length === 1 ? "prompt" : "prompts"}`}
                title={`Included by ${includers(p).join(", ")}`}
                size="small"
                variant="outlined"
              />
            )}
          </Stack>
        ) : (
          <Typography variant="body2" component="span" sx={{ color: "text.secondary" }}>
            Not used
          </Typography>
        ),
    },
    {
      key: "length",
      header: "Length",
      nowrap: true,
      align: "right",
      hideBelow: "sm",
      sortValue: (p) => p.body.length,
      render: (p) => p.body.length.toLocaleString("en-US"),
    },
    {
      key: "updated",
      header: "Updated",
      nowrap: true,
      hideBelow: "sm",
      sortValue: (p) => p.updated_at,
      render: (p) => <span title={p.updated_at}>{relativeTime(p.updated_at)}</span>,
    },
  ];
  const filters = useMemo<FilterDef<PromptOut>[]>(
    () => [
      {
        key: "type",
        label: "Type",
        options: [
          { value: "Agent", label: "Agent" },
          { value: "Session", label: "Session" },
          { value: "Shared", label: "Shared" },
        ],
        match: (p, v) => promptType(p) === v,
      },
      {
        key: "use",
        label: "Use",
        options: [
          { value: "used", label: "Used by an agent, sessions or prompts" },
          { value: "unused", label: "Not used" },
        ],
        match: (p, v) => (v === "used") === isUsed(p),
      },
    ],
    [],
  );

  return (
    <DataTable
      toolbar={actions}
      label="Prompts"
      rows={prompts}
      columns={columns}
      rowKey={(p) => p.id}
      searchText={(p) => `${p.name} ${p.used_by.join(" ")} ${includers(p).join(" ")} ${p.use_for ? kindLabel(p.use_for) : ""} ${p.body}`}
      searchPlaceholder="Search name, agent or text"
      filters={filters}
      initialSort={{ key: "name", dir: "asc" }}
      items="prompts"
      onRowClick={onEdit}
      rowActions={(p) => (
        <RowActions
          what={p.name}
          onEdit={() => onEdit(p)}
          onDelete={() => onDelete(p)}
          deleteBlocked={
            p.used_by.length
              ? "Used by an agent: give it another prompt first"
              : includers(p).length
                ? `Included by ${includers(p).join(", ")}: remove the includes first`
                : undefined
          }
        />
      )}
    />
  );
}
