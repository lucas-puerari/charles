"use client";

import Autocomplete from "@mui/material/Autocomplete";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import { skipToken, useQuery } from "@tanstack/react-query";

import { api, type ProviderOut } from "@/lib/api";

import { OptionLabel } from "@/ui-kit";

/** Pick the task database, the status property and values to follow, and optionally "only mine". */
export function NotionSettings({
  provider,
  onSave,
}: {
  provider: ProviderOut;
  onSave: (config: Record<string, unknown>) => void;
}) {
  const config = provider.config as {
    source_id?: string;
    status_property?: string;
    statuses?: string[];
    assignee_property?: string;
  };
  const sources = useQuery({ queryKey: ["notion", "sources"], queryFn: api.notionSources, staleTime: 5 * 60_000 });
  const sourceId = config.source_id;
  const schema = useQuery({
    queryKey: ["notion", "source", sourceId],
    queryFn: sourceId ? () => api.notionSource(sourceId) : skipToken,
    staleTime: 5 * 60_000,
  });
  const statusProps = (schema.data ?? []).filter((p) => p.type !== "people");
  const people = (schema.data ?? []).filter((p) => p.type === "people");
  const statusProp = statusProps.find((p) => p.name === config.status_property) ?? statusProps[0];
  const selectedSource = (sources.data ?? []).find((s) => s.id === config.source_id) ?? null;

  return (
    <Stack spacing={1.5}>
      <Autocomplete
        size="small"
        options={sources.data ?? []}
        loading={sources.isLoading}
        value={selectedSource}
        getOptionLabel={(o) => o.title}
        isOptionEqualToValue={(a, b) => a.id === b.id}
        onChange={(_e, source) =>
          onSave({
            source_id: source?.id ?? "",
            source_title: source?.title ?? "",
            status_property: "",
            statuses: [],
            assignee_property: "",
          })
        }
        renderOption={(props, o) => (
          <li {...props} key={o.id}>
            <OptionLabel title={o.title} id={o.id} />
          </li>
        )}
        renderInput={(params) => <TextField {...params} label="Task database" />}
      />
      {config.source_id && statusProp && (
        <>
          <TextField
            select
            size="small"
            label="Status property"
            value={statusProp.name}
            onChange={(e) => {
              const prop = statusProps.find((p) => p.name === e.target.value);
              onSave({ status_property: prop?.name, status_type: prop?.type, statuses: [] });
            }}
          >
            {statusProps.map((p) => (
              <MenuItem key={p.name} value={p.name}>
                {p.name}
              </MenuItem>
            ))}
          </TextField>
          <Autocomplete
            multiple
            size="small"
            options={statusProp.options}
            value={config.statuses ?? []}
            onChange={(_e, statuses) =>
              onSave({ status_property: statusProp.name, status_type: statusProp.type, statuses })
            }
            renderInput={(params) => <TextField {...params} label="Statuses that need attention" />}
          />
          {people.length > 0 && (
            <TextField
              select
              size="small"
              required
              label="Assigned to me via"
              helperText="The property that says who a task is assigned to"
              value={config.assignee_property ?? ""}
              onChange={(e) => onSave({ assignee_property: e.target.value })}
            >
              {people.map((p) => (
                <MenuItem key={p.name} value={p.name}>
                  {p.name}
                </MenuItem>
              ))}
            </TextField>
          )}
        </>
      )}
    </Stack>
  );
}
