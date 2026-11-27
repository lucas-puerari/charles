"use client";

import Alert from "@mui/material/Alert";
import Stack from "@mui/material/Stack";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { AnalyticsDashboard } from "@/components/AnalyticsDashboard";
import { RunTrajectories } from "@/components/RunTrajectories";
import { PageActions } from "@/components/Shell";
import { api } from "@/lib/api";
import { parsePeriod, PERIODS } from "@/lib/insights";
import { analyticsUrl, sessionsUrl } from "@/lib/urls";

function AnalyticsPage() {
  const router = useRouter();
  // The period lives in the URL, so a view can be linked and survives a reload.
  const days = parsePeriod(useSearchParams().get("days"));
  // Aggregates over days: a minute is fresh enough, and the page keeps the last period on screen while it loads.
  const { data, error, isPlaceholderData } = useQuery({
    queryKey: ["insights", days],
    queryFn: () => api.insights(days),
    refetchInterval: 60_000,
    placeholderData: (previous) => previous,
  });
  // Read from the runs' conversations, so slower than the overview: its own query, shown once it arrives.
  const trajectories = useQuery({
    queryKey: ["trajectories", days],
    queryFn: () => api.trajectories(days),
    refetchInterval: 60_000,
    placeholderData: (previous) => previous,
  });
  const kinds = useQuery({ queryKey: ["item-kinds"], queryFn: api.itemKinds, staleTime: Infinity });
  const kindLabels = Object.fromEntries((kinds.data ?? []).map((k) => [k.key, k.label]));
  const openSession = (id: number) => router.push(sessionsUrl(id));

  return (
    <Stack spacing={2}>
      <PageActions>
        <ToggleButtonGroup
          exclusive
          size="small"
          aria-label="Period"
          value={days}
          onChange={(_e, value: number | null) => {
            if (value !== null) router.replace(analyticsUrl(value));
          }}
        >
          {PERIODS.map((p) => (
            <ToggleButton key={p} value={p} aria-label={`Last ${String(p)} days`} sx={{ px: 1.5 }}>
              {`${String(p)}d`}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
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
