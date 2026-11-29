"use client";

import Alert from "@mui/material/Alert";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { AnalyticsDashboard } from "@/components/AnalyticsDashboard";
import { RunTrajectories } from "@/components/RunTrajectories";
import { PageActions } from "@/components/Shell";
import { api } from "@/lib/api";
import { isoDay, moveRange, parsePeriod, periodDays, periodQuery, PERIODS, type Preset } from "@/lib/insights";
import { analyticsUrl, sessionsUrl } from "@/lib/urls";

function AnalyticsPage() {
  const router = useRouter();
  // The period lives in the URL, so a view can be linked and survives a reload.
  const period = parsePeriod(useSearchParams());
  const key = periodQuery(period);
  const today = new Date();
  const shown = periodDays(period, today);
  const pick = (side: "from" | "to", day: string) => {
    const range = moveRange(shown, side, day);
    if (range) router.replace(analyticsUrl(range));
  };
  // Aggregates over days: a minute is fresh enough, and the page keeps the last period on screen while it loads.
  const { data, error, isPlaceholderData } = useQuery({
    queryKey: ["insights", key],
    queryFn: () => api.insights(period),
    refetchInterval: 60_000,
    placeholderData: (previous) => previous,
  });
  // Read from the runs' conversations, so slower than the overview: its own query, shown once it arrives.
  const trajectories = useQuery({
    queryKey: ["trajectories", key],
    queryFn: () => api.trajectories(period),
    refetchInterval: 60_000,
    placeholderData: (previous) => previous,
  });
  const kinds = useQuery({ queryKey: ["item-kinds"], queryFn: api.itemKinds, staleTime: Infinity });
  const kindLabels = Object.fromEntries((kinds.data ?? []).map((k) => [k.key, k.label]));
  const openSession = (id: number) => router.push(sessionsUrl(id));

  return (
    <Stack spacing={2}>
      <PageActions>
        {/* The presets, then any from-to range. Wraps on a phone: the presets and two dates do not fit one row there. */}
        <Stack direction="row" useFlexGap spacing={1} sx={{ flexWrap: "wrap", justifyContent: "flex-end" }}>
        <ToggleButtonGroup
          exclusive
          size="small"
          aria-label="Period"
          value={"days" in period ? period.days : null}
          onChange={(_e, value: Preset | null) => {
            if (value !== null) router.replace(analyticsUrl({ days: value }));
          }}
        >
          {PERIODS.map((p) => (
            <ToggleButton key={p} value={p} aria-label={`Last ${String(p)} days`} sx={{ px: 1.5 }}>
              {`${String(p)}d`}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
        {(["from", "to"] as const).map((side) => (
          <TextField
            key={side}
            type="date"
            size="small"
            label={side === "from" ? "From" : "To"}
            value={shown[side]}
            onChange={(e) => pick(side, e.target.value)}
            slotProps={{ inputLabel: { shrink: true }, htmlInput: { max: isoDay(today) } }}
            sx={{ width: { xs: 140, sm: 160 } }}
          />
        ))}
        </Stack>
      </PageActions>
      {error && <Alert severity="error">{error.message}</Alert>}
      {data && (
        <Stack sx={{ opacity: isPlaceholderData ? 0.6 : 1, transition: "opacity 120ms" }}>
          <AnalyticsDashboard data={data} kindLabels={kindLabels} onOpenSession={openSession} />
        </Stack>
      )}
      {trajectories.error && <Alert severity="error">{trajectories.error.message}</Alert>}
      {data && trajectories.data && (
        <Stack sx={{ opacity: trajectories.isPlaceholderData ? 0.6 : 1, transition: "opacity 120ms" }}>
          <RunTrajectories data={trajectories.data} onOpenSession={openSession} />
        </Stack>
      )}
    </Stack>
  );
}

export default function Page() {
  return (
    <Suspense>
      <AnalyticsPage />
    </Suspense>
  );
}
