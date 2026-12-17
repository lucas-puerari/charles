"use client";

import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

export interface Bar {
  key: string;
  label: ReactNode;
  value: number;
  /** The value as shown at the end of the row. */
  display: string;
}

/**
 * A ranked list of horizontal bars, each labelled with its name and value: the bar's length is its share of the
 * largest. One series, so one ink color and no legend; the list's name says what is measured.
 */
export function BarList({ bars, label, empty = "Nothing in this period." }: { bars: readonly Bar[]; label: string; empty?: string }) {
  const max = Math.max(0, ...bars.map((b) => b.value));
  if (bars.length === 0) {
    return (
      <Typography variant="body2" sx={{ color: "text.secondary" }}>
        {empty}
      </Typography>
    );
  }
  return (
    <Box component="ul" aria-label={label} sx={{ listStyle: "none", m: 0, p: 0, display: "grid", gap: 1 }}>
      {bars.map((b) => (
        <Box component="li" key={b.key} sx={{ minWidth: 0 }}>
          <Box sx={{ display: "flex", gap: 1, alignItems: "baseline" }}>
            <Typography variant="body2" noWrap sx={{ flex: 1, minWidth: 0 }}>
              {b.label}
            </Typography>
            <Typography
              variant="body2"
              sx={{ color: "text.secondary", fontVariantNumeric: "tabular-nums" }}>
              {b.display}
            </Typography>
          </Box>
          <Box sx={{ mt: 0.5, height: 6, borderRadius: 1, bgcolor: "action.selected" }}>
            <Box
              data-testid="bar"
              sx={{ height: 1, borderRadius: 1, bgcolor: "text.primary" }}
              style={{ width: `${String(max > 0 ? (b.value / max) * 100 : 0)}%` }}
            />
          </Box>
        </Box>
      ))}
    </Box>
  );
}
