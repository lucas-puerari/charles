"use client";

import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";

import type { Option } from "@/lib/query";

/** A small select for one filter; the empty value means "any". */
export function FilterSelect({
  label,
  value,
  options,
  onChange,
  anyLabel = "Any",
  minWidth = 140,
}: {
  label: string;
  value: string;
  options: Option[];
  onChange: (value: string) => void;
  anyLabel?: string;
  minWidth?: number;
}) {
  return (
    <TextField
      select
      size="small"
      label={label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      // "Any" stays visible when nothing is picked, so the field never looks empty.
      slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}
      sx={{ minWidth }}
    >
      <MenuItem value="">{anyLabel}</MenuItem>
      {options.map((o) => (
        <MenuItem key={o.value} value={o.value}>
          {o.label}
        </MenuItem>
      ))}
    </TextField>
  );
}
