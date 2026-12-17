"use client";

import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

import { InfoTip } from "../InfoTip";

/**
 * One headline number: its label, the value, an optional change against a named period and a line of context.
 * The change is plain text: whether up is good depends on the number, so it carries no color. ``info``: how to read
 * the number, behind an icon next to the label.
 */
export function StatTile({
  label,
  value,
  delta,
  hint,
  info,
}: {
  label: string;
  value: ReactNode;
  delta?: string | null;
  hint?: ReactNode;
  info?: string;
}) {
  return (
    <Paper role="group" aria-label={label} variant="outlined" sx={{ p: 1.5, minWidth: 0 }}>
      <Stack direction="row" spacing={0.5} sx={{ alignItems: "center" }}>
        <Typography
          variant="overline"
          component="p"
          sx={{ color: "text.secondary", lineHeight: 1.6 }}>
          {label}
        </Typography>
        {info && <InfoTip text={info} />}
      </Stack>
      <Typography component="p" sx={{ fontSize: 24, fontWeight: 600, letterSpacing: "-0.02em", lineHeight: 1.3 }}>
        {value}
      </Typography>
      {delta && (
        <Typography variant="caption" component="p" sx={{ color: "text.secondary" }}>
          {delta}
        </Typography>
      )}
      {hint && (
        <Typography variant="caption" component="p" noWrap sx={{ color: "text.secondary" }}>
          {hint}
        </Typography>
      )}
    </Paper>
  );
}
