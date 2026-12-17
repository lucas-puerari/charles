"use client";

import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useState } from "react";

import { MoreTile, Section, Tile, Tiles } from "@/ui-kit";
import { ConversationDrawer } from "@/components/Conversation";
import type { SessionOut } from "@/lib/api";
import { LocalPath } from "@/components/LocalPath";
import { modelName, relativeTime, sessionName, shortPath } from "@/lib/format";

export const MAX_SHOWN = 8;

const STATE: Record<string, { label: string; color: string; order: number }> = {
  waiting: { label: "Needs you", color: "warning.main", order: 0 },
  idle: { label: "Your turn", color: "success.main", order: 1 },
  running: { label: "Working", color: "info.main", order: 2 },
};

function SessionCard({ s, onOpen }: { s: SessionOut; onOpen: () => void }) {
  const state = STATE[s.status] ?? { label: s.status, color: "info.main", order: 3 };
  const name = sessionName(s);
  return (
    <Tile onClick={onOpen} label={`Open conversation: ${name.text}`}>
      <Stack direction="row" spacing={0.75} sx={{ alignItems: "center" }}>
        <Box aria-hidden sx={{ width: 8, height: 8, borderRadius: "50%", bgcolor: state.color, flexShrink: 0 }} />
        <Typography
          variant="caption"
          sx={{ fontWeight: 700, color: state.color }}>
          {state.label}
        </Typography>
        <Typography
          variant="caption"
          sx={{ color: "text.secondary", ml: "auto !important" }}>
          {relativeTime(s.last_event_at)}
        </Typography>
      </Stack>
      <Typography
        variant="body2"
        color={name.fallback ? "text.secondary" : undefined}
        noWrap
        title={name.text}
        sx={{ fontWeight: name.fallback ? 400 : 600, mt: 0.5 }}>
        {name.text}
      </Typography>
      <Typography variant="caption" noWrap component="div" title={s.project_dir ?? undefined} sx={{ color: "text.secondary" }}>
        {s.cli}
        {s.model ? ` · ${modelName(s.model)}` : ""} · <LocalPath path={s.project_dir}>{shortPath(s.project_dir)}</LocalPath>
      </Typography>
    </Tile>
  );
}

const order = (s: SessionOut) => STATE[s.status]?.order ?? 3;

/** Small cards of the online sessions: needs you, then your turn, then working; longest waiting first. */
export function SessionStrip({ sessions }: { sessions: SessionOut[] }) {
  const [openId, setOpenId] = useState<number | null>(null);
  const sorted = [...sessions].sort(
    (a, b) => order(a) - order(b) || (a.last_event_at ?? "").localeCompare(b.last_event_at ?? ""),
  );
  const shown = sorted.slice(0, MAX_SHOWN);
  const hidden = sorted.length - shown.length;
  const needsYou = sessions.filter((s) => s.status === "waiting").length;
  const open = sorted.find((s) => s.id === openId) ?? null;

  return (
    <Section
      title="Sessions"
      count={sessions.length}
      note={
        needsYou > 0 && (
          <Typography variant="caption" sx={{ color: "warning.main" }}>
            {needsYou} need you
          </Typography>
        )
      }
    >
      <Tiles label="Online sessions">
        {shown.map((s) => (
          <SessionCard key={s.id} s={s} onOpen={() => setOpenId(s.id)} />
        ))}
        {hidden > 0 && <MoreTile count={hidden} href="/sessions" />}
      </Tiles>
      {open && (
        <ConversationDrawer
          key={open.id}
          session={open}
          onClose={() => setOpenId(null)}
        />
      )}
    </Section>
  );
}
