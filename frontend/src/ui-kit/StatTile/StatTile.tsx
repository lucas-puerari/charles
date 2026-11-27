"use client";

import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

/**
 * One headline number: its label, the value, an optional change against a named period and a line of context.
 * The change is plain text: whether up is good depends on the number, so it carries no color.
 */
export function StatTile({ label, value, delta, hint }: { label: string; value: ReactNode; delta?: string | null; hint?: ReactNode }) {
  return (
    <Paper role="group" aria-label={label} variant="outlined" sx={{ p: 1.5, minWidth: 0 }}>
      <Typography variant="overline" component="p" color="text.secondary" sx={{ lineHeight: 1.6 }}>
        {label}
      </Typography>
      <Typography component="p" sx={{ fontSize: 24, fontWeight: 600, letterSpacing: "-0.02em", lineHeight: 1.3 }}>
        {value}
      </Typography>
      {delta && (
        <Typography variant="caption" component="p" color="text.secondary">
          {delta}
        </Typography>
      )}
      {hint && (
        <Typography variant="caption" component="p" color="text.secondary" noWrap>
          {hint}
        </Typography>
      )}
    </Paper>
  );
}
