"use client";

import Box from "@mui/material/Box";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import { niceTicks } from "@/lib/insights";

export interface ColumnSeries {
  key: string;
  label: string;
  /** A CSS color, e.g. ``var(--mui-palette-error-main)``: the marks wear it, never the text. */
  color: string;
}

export interface ColumnDatum {
  key: string;
  /** What the axis and tooltip call it ("Nov 27"). */
  label: string;
  /** One value per series, stacked from the baseline in the series' order. */
  values: readonly number[];
}

const AXIS_WIDTH = 44;
const MAX_BAR = 24;
const GAP = 2;

/**
 * Columns over time, one series or several stacked, on one axis that starts at 0. Hovering or focusing a column
 * shows its values; the axis labels only the first, middle and last columns. Two or more series get a legend.
 */
export function ColumnChart({
  label,
  series,
  data,
  format,
  height = 160,
}: {
  label: string;
  series: readonly ColumnSeries[];
  data: readonly ColumnDatum[];
  format: (value: number) => string;
  height?: number;
}) {
  const [active, setActive] = useState<number | null>(null);
  const totals = data.map((d) => d.values.reduce((a, b) => a + b, 0));
  const ticks = niceTicks(Math.max(0, ...totals));
  const top = Math.max(...ticks);
  const px = (v: number) => (v / top) * height;
  const labelled = new Set([
    0,
    Math.floor((data.length - 1) / 2),
    data.length - 1,
  ]);
  const shown = active === null ? undefined : data[active];

  return (
    <Box role="figure" aria-label={label}>
      {series.length > 1 && (
        <Box
          sx={{ display: "flex", gap: 2, mb: 1 }}
          aria-label="Legend"
          role="list"
        >
          {series.map((s) => (
            <Box
              role="listitem"
              key={s.key}
              sx={{ display: "flex", alignItems: "center", gap: 0.75 }}
            >
              <Box
                sx={{ width: 10, height: 10, borderRadius: "2px" }}
                style={{ background: s.color }}
              />
              <Typography variant="caption" color="text.secondary">
                {s.label}
              </Typography>
            </Box>
          ))}
        </Box>
      )}
      <Box sx={{ display: "flex" }}>
        <Box
          sx={{
            position: "relative",
            width: AXIS_WIDTH,
            flexShrink: 0,
            height,
          }}
          aria-hidden
        >
          {ticks.map((t) => (
            <Typography
              key={t}
              variant="caption"
              color="text.secondary"
              sx={{
                position: "absolute",
                right: 8,
                transform: "translateY(50%)",
                lineHeight: 1,
                fontVariantNumeric: "tabular-nums",
              }}
              style={{ bottom: px(t) }}
            >
              {format(t)}
            </Typography>
          ))}
        </Box>
        <Box
          sx={{ position: "relative", flex: 1, minWidth: 0 }}
          onMouseLeave={() => setActive(null)}
        >
          <Box sx={{ position: "relative", height }}>
            {ticks.map((t) => (
              <Box
                key={t}
                aria-hidden
                sx={{
                  position: "absolute",
                  left: 0,
                  right: 0,
                  height: "1px",
                  bgcolor: "divider",
                }}
                style={{ bottom: px(t) }}
              />
            ))}
            <Box
              component="ul"
              aria-label={`${label}, per column`}
              sx={{
                position: "relative",
                display: "flex",
                listStyle: "none",
                m: 0,
                p: 0,
                height,
              }}
            >
              {data.map((d, i) => {
                const last = d.values.findLastIndex((v) => v > 0);
                return (
                  <Box
                    component="li"
                    key={d.key}
                    tabIndex={0}
                    aria-label={`${d.label}: ${series.map((s, j) => `${s.label} ${format(d.values[j] ?? 0)}`).join(", ")}`}
                    onMouseEnter={() => setActive(i)}
                    onFocus={() => setActive(i)}
                    onBlur={() => setActive(null)}
                    sx={{
                      flex: 1,
                      minWidth: 0,
                      display: "flex",
                      flexDirection: "column-reverse",
                      alignItems: "center",
                      gap: `${String(GAP)}px`,
                      outline: "none",
                      opacity: active === null || active === i ? 1 : 0.45,
                      "&:focus-visible": { bgcolor: "action.hover" },
                    }}
                  >
                    {series.map((s, j) => {
                      const v = d.values[j] ?? 0;
                      return v > 0 ? (
                        <Box
                          key={s.key}
                          data-testid="segment"
                          sx={{
                            width: `min(${String(MAX_BAR)}px, 70%)`,
                            flexShrink: 0,
                          }}
                          style={{
                            height: Math.max(1, px(v) - GAP),
                            background: s.color,
                            borderRadius: j === last ? "4px 4px 0 0" : 0,
                          }}
                        />
                      ) : null;
                    })}
                  </Box>
                );
              })}
            </Box>
          </Box>
          {shown && active !== null && (
            <Paper
              role="tooltip"
              variant="outlined"
              sx={{
                position: "absolute",
                top: 0,
                transform: "translate(-50%, -100%)",
                px: 1,
                py: 0.5,
                pointerEvents: "none",
                whiteSpace: "nowrap",
                zIndex: 1,
              }}
              style={{
                left: `${String(((active + 0.5) / data.length) * 100)}%`,
              }}
            >
              <Typography variant="caption" component="p" fontWeight={600}>
                {shown.label}
              </Typography>
              {series.map((s, j) => (
                <Box
                  key={s.key}
                  sx={{ display: "flex", alignItems: "center", gap: 0.75 }}
                >
                  <Box
                    sx={{ width: 8, height: 8, borderRadius: "2px" }}
                    style={{ background: s.color }}
                  />
                  <Typography variant="caption">{`${s.label} ${format(shown.values[j] ?? 0)}`}</Typography>
                </Box>
              ))}
            </Paper>
          )}
          <Box aria-hidden sx={{ position: "relative", height: 18, mt: 0.5 }}>
            {data.map((d, i) =>
              labelled.has(i) ? (
                <Typography
                  key={d.key}
                  variant="caption"
                  color="text.secondary"
                  sx={{
                    position: "absolute",
                    transform: "translateX(-50%)",
                    whiteSpace: "nowrap",
                  }}
                  style={{
                    left: `${String(((i + 0.5) / data.length) * 100)}%`,
                  }}
                >
                  {d.label}
                </Typography>
              ) : null,
            )}
          </Box>
        </Box>
      </Box>
    </Box>
  );
}
