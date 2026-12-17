"use client";

import NorthEast from "@mui/icons-material/NorthEast";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import NextLink from "next/link";
import type { ReactNode } from "react";

/** A value that leads somewhere else in the console: plain text in an outlined chip, with an arrow. */
export function LinkChip({ href, children, label, title }: { href: string; children: ReactNode; label: string; title?: string }) {
  return (
    <Chip
      size="small"
      variant="outlined"
      clickable
      component={NextLink}
      href={href}
      // Inside a clickable row the chip goes to its own page: the row must not open as well.
      onClick={(e: React.MouseEvent) => e.stopPropagation()}
      aria-label={label}
      title={title ?? label}
      label={
        <Stack direction="row" spacing={0.5} component="span" sx={{ alignItems: "center" }}>
          <span>{children}</span>
          <NorthEast sx={{ fontSize: 14 }} />
        </Stack>
      }
      // "&&" beats table rules that colour every link blue.
      sx={{ "&&": { color: "text.primary" }, fontWeight: 600, fontVariantNumeric: "tabular-nums" }}
    />
  );
}
