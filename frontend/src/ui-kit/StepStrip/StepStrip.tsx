"use client";

import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";

/**
 * How a step is drawn. The theme is mono, so kinds of work differ by height first and ink depth second (``faint`` is
 * short and light, ``mid`` taller, ``ink`` full height and dark): told apart without telling grays apart. An outline
 * marks where a person stepped in, and color is kept for the one state worth spotting: ``alert``.
 */
export type StepTone = "marker" | "faint" | "mid" | "ink" | "alert";

export interface StripStep {
  tone: StepTone;
  /** What the step was, shown on hover. */
  label: string;
}

const HEIGHT = 14;
// Cells stand on one baseline, so the strip reads as a profile: low while exploring, high while checking.
const HEIGHTS: Record<StepTone, number> = { marker: HEIGHT, faint: 5, mid: 9, ink: HEIGHT, alert: HEIGHT };

const FILL: Record<StepTone, string> = {
  marker: "transparent",
  faint: "text.disabled",
  mid: "text.secondary",
  ink: "text.primary",
  alert: "error.main",
};

function Cell({ tone, title }: { tone: StepTone; title?: string }) {
  return (
    <Box
      component="span"
      data-tone={tone}
      title={title}
      sx={{
        display: "inline-block",
        width: 6,
        height: HEIGHTS[tone],
        borderRadius: "2px",
        bgcolor: FILL[tone],
        // The outline sits inside the cell, so a prompt takes the same room as any other step.
        boxShadow: tone === "marker" ? "inset 0 0 0 1.5px var(--mui-palette-text-primary)" : undefined,
      }}
    />
  );
}

/**
 * A run's steps in order, one small cell each, wrapping onto more lines when long. Each cell names its step on hover;
 * ``label`` names the strip for assistive tech, which reads ``summary`` instead of the cells.
 */
export function StepStrip({ steps, label, summary }: { steps: readonly StripStep[]; label: string; summary: string }) {
  return (
    <Box
      role="img"
      aria-label={`${label}: ${summary}`}
      sx={{ display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "2px", py: 0.5, "& > span": { flexShrink: 0 } }}
    >
      {steps.map((s, i) => (
        <Cell key={i} tone={s.tone} title={`${String(i + 1)}. ${s.label}`} />
      ))}
    </Box>
  );
}

/** What the strip's tones mean, in one row: always shown next to strips, so no tone stands for itself alone. */
export function StepLegend({ items }: { items: readonly { tone: StepTone; label: string }[] }) {
  return (
    <Box component="ul" aria-label="Legend" sx={{ listStyle: "none", m: 0, p: 0, display: "flex", flexWrap: "wrap", gap: 2 }}>
      {items.map((item) => (
        <Box component="li" key={item.tone} sx={{ display: "flex", alignItems: "flex-end", gap: 0.75 }}>
          <Cell tone={item.tone} />
          <Typography variant="caption" color="text.secondary">
            {item.label}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
