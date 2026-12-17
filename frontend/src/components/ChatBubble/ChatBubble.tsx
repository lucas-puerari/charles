import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";

import { MarkdownView } from "@/ui-kit";
import { relativeTime } from "@/lib/format";

/** Who wrote a chat message: you, an agent, or Charles itself. */
export type ChatRole = "user" | "agent" | "charles";

const AUTHOR: Record<ChatRole, string> = { user: "You", agent: "Agent", charles: "Charles" };

/**
 * One message of a chat with an agent: yours on the right, the others on the left.
 * An agent's message is Markdown unless ``plain`` (a reply draft is the plain text it will post).
 */
export function ChatBubble({ role, text, at, plain = false }: { role: ChatRole; text: string; at: string | null; plain?: boolean }) {
  const mine = role === "user";
  const asText = mine || plain;
  return (
    <Stack sx={{ alignItems: mine ? "flex-end" : "flex-start" }}>
      <Box
        sx={{
          maxWidth: "90%",
          px: 1.5,
          py: 1,
          borderRadius: 2,
          bgcolor: mine ? "primary.main" : "action.hover",
          color: mine ? "primary.contrastText" : "text.primary",
          whiteSpace: asText ? "pre-wrap" : undefined,
          overflowWrap: "anywhere",
          fontSize: 14,
        }}
      >
        {asText ? text : <MarkdownView source={text} />}
      </Box>
      <Typography
        variant="caption"
        sx={{ color: "text.secondary", mt: 0.25 }}>
        {AUTHOR[role]}
        {at ? ` · ${relativeTime(at)}` : ""}
      </Typography>
    </Stack>
  );
}
