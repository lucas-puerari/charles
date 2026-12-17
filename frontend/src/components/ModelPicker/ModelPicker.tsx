"use client";

import Autocomplete, { createFilterOptions } from "@mui/material/Autocomplete";
import TextField from "@mui/material/TextField";
import { useQuery } from "@tanstack/react-query";

import { api, type ModelOut } from "@/lib/api";

const filter = createFilterOptions<ModelOut>({
  stringify: (m) => `${m.label} ${m.id} ${m.provider ?? ""}`,
});

/**
 * Pick the model of a CLI from what that CLI lists (grouped by provider), or type any id it accepts.
 * Empty means the CLI's own default. The list follows ``cli``: each CLI has its own providers and ids.
 */
export function ModelPicker({
  cli,
  value,
  onChange,
  helperText = "Empty: the CLI's default model",
}: {
  cli: string;
  value: string | null;
  onChange: (model: string | null) => void;
  /** Hint under the field; null hides it (a listing error is always shown). */
  helperText?: string | null;
}) {
  const models = useQuery({
    queryKey: ["run-models", cli],
    queryFn: () => api.runModels(cli),
    enabled: Boolean(cli),
    staleTime: 10 * 60_000,
  });
  const options = models.data ?? [];
  const selected: ModelOut | string | null = value
    ? (options.find((m) => m.id === value) ?? value)
    : null;

  return (
    <Autocomplete<ModelOut, false, false, true>
      freeSolo
      autoHighlight
      options={options}
      loading={models.isLoading}
      value={selected}
      groupBy={(m) => m.provider ?? "Other"}
      getOptionLabel={(m) => (typeof m === "string" ? m : m.id)}
      filterOptions={filter}
      // ``selected`` is the listed model for a listed id; a typed id that is not listed matches no option.
      isOptionEqualToValue={(a, b) => typeof b !== "string" && a.id === b.id}
      renderOption={(props, m) => {
        const { key, ...rest } = props as typeof props & { key: string };
        return (
          <li key={key} {...rest}>
            {m.label}
          </li>
        );
      }}
      onChange={(_e, m) =>
        onChange(
          m === null ? null : typeof m === "string" ? m.trim() || null : m.id,
        )
      }
      onInputChange={(_e, text, reason) => {
        // Typing a custom id and leaving the field keeps it, like picking it from the list.
        if (reason === "input" && !text.trim()) onChange(null);
      }}
      renderInput={(params) => (
        <TextField
          {...params}
          label="Model"
          placeholder={`Default of ${cli}`}
          helperText={
            models.isError
              ? `Could not list the models of ${cli}: type the id`
              : (helperText ?? undefined)
          }
          onBlur={(e) => {
            const text = e.target.value.trim();
            if (text && text !== value && !options.some((m) => m.id === text))
              onChange(text);
          }}
        />
      )}
    />
  );
}
