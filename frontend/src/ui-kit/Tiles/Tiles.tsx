"use client";

import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import type { ReactNode } from "react";

/** Width shared by every tile, so strips on the same page line up. */
export const TILE_WIDTH = 248;

/** Small cards side by side, wrapping onto new lines. */
export function Tiles({ children, label }: { children: ReactNode; label?: string }) {
  return (
    <Box role="list" aria-label={label} sx={{ display: "flex", flexWrap: "wrap", gap: 1 }}>
      {children}
    </Box>
  );
}

/** One card of a strip; ``dense`` for a single-line tile with an action on the right. */
export function Tile({ children, dense = false, onClick, label }: { children: ReactNode; dense?: boolean; onClick?: () => void; label?: string }) {
  const sx = {
    width: TILE_WIDTH,
    flexShrink: 0,
    ...(dense ? { display: "flex", alignItems: "center", gap: 1, pl: 1.25, pr: 0.5, py: 0.5 } : { p: 1.25 }),
  };
  if (onClick) {
    return (
      <Box role="listitem">
        <Paper component={ButtonBase} onClick={onClick} aria-label={label} variant="outlined" sx={{ ...sx, textAlign: "left", display: "block" }}>
          {children}
        </Paper>
      </Box>
    );
  }
  return (
    <Paper role="listitem" variant="outlined" sx={sx}>
      {children}
    </Paper>
  );
}

/** The last tile when not everything fits: "+N more", linking to the full list. */
export function MoreTile({ count, href }: { count: number; href: string }) {
  return (
    <Box role="listitem" sx={{ display: "flex" }}>
      <ButtonBase
        component={NextLink}
        href={href}
        sx={{ width: TILE_WIDTH, border: 1, borderColor: "divider", borderStyle: "dashed", borderRadius: 1, p: 1.25, color: "text.secondary" }}
      >
        <Typography variant="body2">+{count} more</Typography>
      </ButtonBase>
    </Box>
  );
}
