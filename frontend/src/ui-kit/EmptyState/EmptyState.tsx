"use client";

import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

/** What a list shows when it has nothing, with an optional next step. */
export function EmptyState({ children, action, bare }: { children: ReactNode; action?: ReactNode; bare?: boolean }) {
  const body = (
    <Stack spacing={1.5} alignItems="flex-start">
      <Typography variant="body2" color="text.secondary" component="div">
        {children}
      </Typography>
      {action}
    </Stack>
  );
  if (bare) return <Stack sx={{ p: 2 }}>{body}</Stack>;
  return (
    <Paper variant="outlined" sx={{ p: 3 }}>
      {body}
    </Paper>
  );
}
