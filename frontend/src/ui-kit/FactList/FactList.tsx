"use client";

import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

export interface Fact {
  label: string;
  value: ReactNode;
}

/** Label and value pairs in two aligned columns; false or null entries are skipped. */
export function FactList({ facts }: { facts: (Fact | false | null | undefined)[] }) {
  const shown = facts.filter((f): f is Fact => Boolean(f));
  return (
    <Box component="dl" sx={{ m: 0, display: "grid", gridTemplateColumns: "minmax(110px, max-content) 1fr", columnGap: 2, rowGap: 0.75 }}>
      {shown.map((f) => (
        <Box key={f.label} sx={{ display: "contents" }}>
          <Typography component="dt" variant="body2" sx={{ color: "text.secondary" }}>
            {f.label}
          </Typography>
          <Typography component="dd" variant="body2" sx={{ m: 0, minWidth: 0, overflowWrap: "anywhere" }}>
            {f.value}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
