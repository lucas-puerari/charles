"use client";

import InfoOutlined from "@mui/icons-material/InfoOutlined";
import Box from "@mui/material/Box";
import Tooltip from "@mui/material/Tooltip";

/**
 * How to read what it sits next to (a title, a label): an info icon that shows ``text`` on hover or focus.
 * Focusable so the keyboard reaches it too; the text names the icon for screen readers.
 */
export function InfoTip({ text }: { text: string }) {
  return (
    <Tooltip title={text}>
      <Box component="span" tabIndex={0} sx={{ display: "inline-flex", color: "text.secondary" }}>
        <InfoOutlined sx={{ fontSize: 16 }} />
      </Box>
    </Tooltip>
  );
}
