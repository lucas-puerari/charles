"use client";

import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import type { Theme } from "@mui/material/styles";

import type { DiffLine } from "@/lib/diff";

const MONO = "ui-monospace, SFMono-Regular, Menlo, monospace";

const SIGN: Record<DiffLine["kind"], string> = { add: "+", del: "−", context: " ", hunk: "" };

const tint = (channel: "success" | "error") => (t: Theme) =>
  `rgba(${t.vars?.palette[channel].mainChannel ?? "0 0 0"} / 0.14)`;

const LINE_SX = {
  add: { bgcolor: tint("success") },
  del: { bgcolor: tint("error") },
  context: {},
  hunk: { color: "text.secondary", bgcolor: "action.hover" },
} as const;

/** "+3 −1": lines added and removed, coloured. */
export function DiffStat({ added, removed }: { added: number; removed: number }) {
  return (
    <Box component="span" aria-label={`${added} added, ${removed} removed`} sx={{ fontFamily: MONO, whiteSpace: "nowrap" }}>
      <Box component="span" sx={{ color: "success.main" }}>{`+${added}`}</Box>{" "}
      <Box component="span" sx={{ color: "error.main" }}>{`−${removed}`}</Box>
    </Box>
  );
}

/** Lines of a diff, one per row, tinted green when added and red when removed. */
export function DiffView({ lines, maxHeight = 360 }: { lines: DiffLine[]; maxHeight?: number | "none" }) {
  if (lines.length === 0) {
    return (
      <Typography variant="caption" sx={{ color: "text.secondary" }}>No line changes.
              </Typography>
    );
  }
  return (
    <Box
      role="table"
      aria-label="Diff"
      sx={{ fontFamily: MONO, fontSize: 12, maxHeight, overflow: "auto", border: 1, borderColor: "divider", borderRadius: 1 }}
    >
      {lines.map((line, i) => (
        <Box
          key={i}
          role="row"
          data-kind={line.kind}
          sx={{ display: "flex", whiteSpace: "pre-wrap", overflowWrap: "anywhere", ...LINE_SX[line.kind] }}
        >
          <Box component="span" aria-hidden="true" sx={{ flexShrink: 0, width: "2ch", textAlign: "center", color: "text.secondary", userSelect: "none" }}>
            {SIGN[line.kind]}
          </Box>
          <Box component="span" role="cell" sx={{ minWidth: 0, pr: 1 }}>
            {line.text || " "}
          </Box>
        </Box>
      ))}
    </Box>
  );
}
