"use client";

import Autocomplete from "@mui/material/Autocomplete";
import TextField from "@mui/material/TextField";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

const HELP = "How hard the model thinks; empty: the CLI's default";

/**
 * Pick the reasoning effort of a CLI from the levels it takes. When the CLI's levels depend on the provider
 * (opencode variants), any other word can be typed as well. Empty means the CLI's default.
 */
export function EffortPicker({
  cli,
  value,
  onChange,
  helperText = HELP,
}: {
  cli: string;
  value: string | null;
  onChange: (effort: string | null) => void;
  /** Hint under the field; null hides it. */
  helperText?: string | null;
}) {
  const efforts = useQuery({
    queryKey: ["run-efforts"],
    queryFn: api.runEfforts,
    staleTime: Infinity,
  });
  const spec = efforts.data?.find((e) => e.cli === cli);
  const levels = spec?.levels ?? [];

  return (
    <Autocomplete<string, false, false, boolean>
      freeSolo={spec?.custom ?? false}
      autoHighlight
      options={levels}
      loading={efforts.isLoading}
      value={value}
      onChange={(_e, level) => onChange(level?.trim() || null)}
      renderInput={(params) => (
        <TextField
          {...params}
          label="Effort"
          placeholder="Default"
          // Free-text levels are always explained, even when the hint is hidden.
          helperText={
            spec?.custom
              ? [helperText, "other variants of the provider work too"].filter(Boolean).join("; ")
              : (helperText ?? undefined)
          }
          onBlur={(e) => {
            const text = e.target.value.trim();
            if (spec?.custom && text !== (value ?? "")) onChange(text || null);
          }}
        />
      )}
    />
  );
}
