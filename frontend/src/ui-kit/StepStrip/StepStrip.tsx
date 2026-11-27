"use client";

import Box from "@mui/material/Box";
import type { Theme } from "@mui/material/styles";
import Typography from "@mui/material/Typography";

/**
 * How a step is drawn: three hues for kinds of work, an outline where a person stepped in, and the error color for
 * a failure. Any step can sit next to any other, so the hues were checked as a set on every pair, for normal and
 * color-blind vision, on both surfaces (blue, aqua, yellow and the error red, each stepped for light and dark).
 */
export type StepTone = "outline" | "blue" | "aqua" | "yellow" | "alert";

const FILL: Record<Exclude<StepTone, "outline" | "alert">, { light: string; dark: string }> = {
  blue: { light: "#2a78d6", dark: "#3987e5" },
  aqua: { light: "#1baf7a", dark: "#199e70" },
  yellow: { light: "#eda100", dark: "#c98500" },
};

const cellSx = (tone: StepTone) => (theme: Theme) => {
  if (tone === "outline") {
    // The outline sits inside the cell, so a prompt takes the same room as any other step.
    return { boxShadow: "inset 0 0 0 1.5px var(--mui-palette-text-primary)" };
  }
  if (tone === "alert") return { bgcolor: "error.main" };
  return { bgcolor: FILL[tone].light, ...theme.applyStyles("dark", { bgcolor: FILL[tone].dark }) };
};

export interface StripStep {
  tone: StepTone;
  /** What the step was, shown on hover. */
  label: string;
}

function Cell({ tone, title }: { tone: StepTone; title?: string }) {
  return (
    <Box
      component="span"
      data-tone={tone}
      title={title}
      sx={[{ display: "inline-block", flexShrink: 0, width: 6, height: 14, borderRadius: "2px" }, cellSx(tone)]}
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
      sx={{ display: "flex", flexWrap: "wrap", gap: "2px", py: 0.5 }}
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
        <Box component="li" key={item.tone} sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
          <Cell tone={item.tone} />
          <Typography variant="caption" color="text.secondary">
            {item.label}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
