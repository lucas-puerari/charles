"use client";

import ContentCopyOutlined from "@mui/icons-material/ContentCopyOutlined";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import { useState } from "react";

/** Copies ``text`` to the clipboard; the tooltip says what it copies, then "Copied". */
export function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Tooltip title={copied ? "Copied" : label} onClose={() => setCopied(false)}>
      <IconButton
        size="small"
        aria-label={label}
        onClick={() => {
          // The DOM types say always present, but it is undefined outside a secure context.
          const clipboard = navigator.clipboard as Clipboard | undefined;
          void clipboard?.writeText(text).then(
            () => setCopied(true),
            () => setCopied(false),
          );
        }}
      >
        <ContentCopyOutlined fontSize="small" />
      </IconButton>
    </Tooltip>
  );
}
