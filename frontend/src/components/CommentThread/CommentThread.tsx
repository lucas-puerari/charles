import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";

import { relativeTime } from "@/lib/format";
import type { ThreadComment } from "@/lib/items";

/** A comment thread in full, oldest first: who wrote each comment, when, and all of its text. */
export function CommentThread({ comments }: { comments: ThreadComment[] }) {
  return (
    <Stack component="ol" aria-label="Thread" spacing={1.25} sx={{ m: 0, p: 0, listStyle: "none" }}>
      {comments.map((c, i) => (
        <Stack key={i} component="li" spacing={0.25} sx={{ borderLeft: 2, borderColor: "divider", pl: 1.25 }}>
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            <Typography
              component="span"
              variant="caption"
              sx={{ fontWeight: 600, color: "text.primary" }}>
              {c.author ?? "Someone"}
            </Typography>
            {c.at ? ` · ${relativeTime(c.at)}` : ""}
          </Typography>
          <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {c.text || "(no text)"}
          </Typography>
        </Stack>
      ))}
    </Stack>
  );
}
