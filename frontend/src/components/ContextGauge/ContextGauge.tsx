"use client";

import Box from "@mui/material/Box";
import LinearProgress from "@mui/material/LinearProgress";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";

import type { SessionOut } from "@/lib/api";
import { formatCompact, formatFull } from "@/lib/format";

/** Green while there is room, amber as it fills, red when the agent is about to compact or run out. */
export function contextTone(share: number): "success" | "warning" | "error" {
  if (share < 0.6) return "success";
  return share < 0.85 ? "warning" : "error";
}

/**
 * How full the session's context is: what its last request sent, against its model's window when a CLI catalog
 * knows it (then a bar and a share), else the tokens alone. Nothing before the first request.
 */
export function ContextGauge({ session }: { session: Pick<SessionOut, "context_tokens" | "context_window"> }) {
  const { context_tokens: tokens, context_window: window } = session;
  if (tokens <= 0) return null;
  if (!window) {
    return (
      <Tooltip title={`${formatFull(tokens)} tokens in the context; the model's context size is unknown`}>
        <Typography
          variant="caption"
          sx={{ color: "text.secondary", alignSelf: "center" }}>
          {`${formatCompact(tokens)} context`}
        </Typography>
      </Tooltip>
    );
  }
  const share = Math.min(tokens / window, 1);
  const percent = Math.round(share * 100);
  return (
    <Tooltip title={`${formatFull(tokens)} of ${formatFull(window)} tokens in the context, as of the last request`}>
      <Stack
        direction="row"
        spacing={0.75}
        sx={{ alignItems: "center", alignSelf: "center" }}>
        <Box sx={{ width: 56 }}>
          <LinearProgress
            variant="determinate"
            value={percent}
            color={contextTone(share)}
            aria-label="Context used"
            sx={{ height: 6, borderRadius: 3 }}
          />
        </Box>
        <Typography variant="caption" sx={{ color: "text.secondary" }}>
          {`${percent}% context`}
        </Typography>
      </Stack>
    </Tooltip>
  );
}
