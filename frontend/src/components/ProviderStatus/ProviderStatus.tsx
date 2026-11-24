"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import ButtonBase from "@mui/material/ButtonBase";
import CircularProgress from "@mui/material/CircularProgress";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api, type ProviderOut } from "@/lib/api";
import { FONT_MONO } from "@/lib/theme";
import { relativeTime } from "@/lib/format";
import { providerTitle } from "@/lib/items";

import { BrandIcon } from "@/components/BrandIcon";

/** "4m ago" only changes once a minute, so the clock ticks every 30 seconds, not every second. */
const TICK_MS = 30_000;

function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), TICK_MS);
    return () => clearInterval(id);
  }, []);
  return now;
}

function useActiveProviders(): ProviderOut[] {
  const providers = useQuery({ queryKey: ["providers"], queryFn: api.providers });
  return (providers.data ?? []).flatMap((c) => c.providers).filter((p) => p.active);
}

function useSync(p: ProviderOut) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.syncProvider(p.kind),
    // A failed sync still answers: the provider then carries its error, shown on the chip.
    meta: { success: (data) => ((data as ProviderOut).last_error ? null : `${providerTitle(p)} synced`) },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["providers"] });
      void queryClient.invalidateQueries({ queryKey: ["inbox"] });
    },
  });
}

function ProviderChip({ p, now }: { p: ProviderOut; now: Date }) {
  const sync = useSync(p);
  const label = providerTitle(p);
  const failed = Boolean(p.last_error);
  const when = failed ? "failed" : relativeTime(p.last_sync_at, now);
  const tip = failed ? `${label}: last sync failed. Check now` : `${label}: synced ${when}. Check now`;
  return (
    <Tooltip title={tip}>
      <ButtonBase
        aria-label={tip}
        onClick={() => sync.mutate()}
        disabled={sync.isPending}
        sx={{
          gap: 0.75,
          px: 1,
          height: 28,
          borderRadius: 1,
          border: 1,
          borderColor: failed ? "error.main" : "divider",
          color: failed ? "error.main" : "text.secondary",
          "&:hover": { borderColor: "text.secondary", color: "text.primary" },
        }}
      >
        {sync.isPending ? <CircularProgress size={14} /> : <BrandIcon kind={p.brand} size={14} />}
        <Typography component="span" sx={{ fontFamily: FONT_MONO, fontSize: 12, color: "inherit" }}>
          {when}
        </Typography>
      </ButtonBase>
    </Tooltip>
  );
}

/** One small chip per active provider, next to the Home title: when it last synced; a click checks it now. */
export function ProviderStatus() {
  const active = useActiveProviders();
  const now = useNow();
  if (active.length === 0) return null;
  return (
    <Stack direction="row" spacing={0.75} role="group" aria-label="Providers" sx={{ ml: "auto !important", flexWrap: "wrap" }}>
      {active.map((p) => (
        <ProviderChip key={p.kind} p={p} now={now} />
      ))}
    </Stack>
  );
}

function ProviderAlert({ p }: { p: ProviderOut }) {
  const sync = useSync(p);
  return (
    <Alert
      severity="error"
      action={
        <Button color="inherit" size="small" onClick={() => sync.mutate()} loading={sync.isPending}>
          Retry
        </Button>
      }
    >
      {providerTitle(p)} sync failed: {p.last_error}
    </Alert>
  );
}

/** A failed sync is the only provider state worth the top of the page: one alert per failing provider. */
export function ProviderAlerts() {
  const failing = useActiveProviders().filter((p) => p.last_error);
  if (failing.length === 0) return null;
  return (
    <Stack spacing={1}>
      {failing.map((p) => (
        <ProviderAlert key={p.kind} p={p} />
      ))}
    </Stack>
  );
}
