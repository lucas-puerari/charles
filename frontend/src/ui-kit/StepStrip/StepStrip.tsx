"use client";

import Box from "@mui/material/Box";
import type { Theme } from "@mui/material/styles";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";

/**
 * How a step is drawn: three hues for kinds of work, solid ink where a person stepped in (no fourth hue clears every
 * pair on both themes, ink does), and the error color for a failure. Any step can sit next to any other, so the hues were checked as a set on every pair, for normal and
 * color-blind vision, on both surfaces (blue, aqua, yellow and the error red, each stepped for light and dark).
 */
export type StepTone = "ink" | "blue" | "aqua" | "yellow" | "alert";

const FILL: Record<Exclude<StepTone, "ink" | "alert">, { light: string; dark: string }> = {
  blue: { light: "#2a78d6", dark: "#3987e5" },
  aqua: { light: "#1baf7a", dark: "#199e70" },
  yellow: { light: "#eda100", dark: "#c98500" },
};

const cellSx = (tone: StepTone) => (theme: Theme) => {
  if (tone === "ink") return { bgcolor: "text.primary" };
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

const FADE = 24;

/** A mask that fades the strip out at each side with more steps beyond it; ``undefined`` when nothing is hidden. */
export function edgeMask(start: boolean, end: boolean): string | undefined {
  if (!start && !end) return undefined;
  const left = start ? `transparent 0, #000 ${String(FADE)}px` : "#000 0";
  const right = end ? `#000 calc(100% - ${String(FADE)}px), transparent 100%` : "#000 100%";
  return `linear-gradient(to right, ${left}, ${right})`;
}

/**
 * A run's steps in order on one line, one small cell each, scrolling sideways when longer than its room; a side
 * with more steps beyond it fades out. Each cell names its step on hover; ``label`` names the strip for assistive
 * tech, which reads ``summary`` instead of the cells.
 */
export function StepStrip({ steps, label, summary }: { steps: readonly StripStep[]; label: string; summary: string }) {
  const [box, setBox] = useState<HTMLDivElement | null>(null);
  const [edges, setEdges] = useState({ start: false, end: false });

  useEffect(() => {
    if (!box) return undefined;
    const measure = () => {
      // A pixel of slack: zoomed pages round the scroll width.
      setEdges({ start: box.scrollLeft > 0, end: box.scrollLeft + box.clientWidth < box.scrollWidth - 1 });
    };
    measure();
    box.addEventListener("scroll", measure, { passive: true });
    window.addEventListener("resize", measure);
    return () => {
      box.removeEventListener("scroll", measure);
      window.removeEventListener("resize", measure);
    };
  }, [box, steps.length]);

  const mask = edgeMask(edges.start, edges.end);
  return (
    <Box
      ref={setBox}
      role="img"
      aria-label={`${label}: ${summary}`}
      sx={{ display: "flex", gap: "2px", py: 0.5, overflowX: "auto", scrollbarWidth: "none", "&::-webkit-scrollbar": { display: "none" } }}
      style={{ maskImage: mask, WebkitMaskImage: mask }}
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
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            {item.label}
          </Typography>
        </Box>
      ))}
    </Box>
  );
}
