"use client";

import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

/** A titled block of a page: heading, an optional count and note, then its content. */
export function Section({
  title,
  count,
  note,
  actions,
  children,
}: {
  title: string;
  count?: number;
  /** A short highlight next to the count, e.g. "2 need you". */
  note?: ReactNode;
  /** Controls on the right of the heading. */
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Box component="section" aria-label={title}>
      <Stack
        direction="row"
        spacing={1}
        sx={{ alignItems: "center", mb: 1 }}>
        <Typography variant="subtitle1" component="h2" sx={{ fontWeight: 600 }}>
          {title}
        </Typography>
        {count !== undefined && (
          <Typography
            variant="body2"
            sx={{ color: "text.primary", display: "inline-flex", alignItems: "center", justifyContent: "center", width: 22, height: 22, flexShrink: 0, fontSize: 11, borderRadius: "50%", bgcolor: "action.selected" }}>
            {count}
          </Typography>
        )}
        {note}
        {actions && (
          <Stack direction="row" spacing={1} sx={{ ml: "auto !important" }}>
            {actions}
          </Stack>
        )}
      </Stack>
      {children}
    </Box>
  );
}
