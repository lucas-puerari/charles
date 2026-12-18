"use client";

import SendOutlined from "@mui/icons-material/SendOutlined";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import type { ReactNode } from "react";

/**
 * The box to write to an agent, the same everywhere: a growing field with the send button beside it;
 * Cmd/Ctrl+Enter sends, as the placeholder says. ``label`` names the field (and is its placeholder unless ``placeholder`` says otherwise);
 * ``canSend`` defaults to "there is text", for a message that may go out empty (a picked option, a fresh draft).
 * ``disabled`` locks the field too; ``sending`` shows the button busy and blocks a second send.
 * ``actions`` go before the send button, for a quieter way out (decline, discard).
 */
export function MessageComposer({
  value,
  onChange,
  onSend,
  label,
  placeholder = label,
  sendLabel = "Send",
  canSend = value.trim() !== "",
  sending = false,
  disabled = false,
  maxLength,
  autoFocus,
  actions,
}: {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  label: string;
  placeholder?: string;
  sendLabel?: string;
  canSend?: boolean;
  sending?: boolean;
  disabled?: boolean;
  maxLength?: number;
  autoFocus?: boolean;
  actions?: ReactNode;
}) {
  const ready = canSend && !disabled && !sending;
  const send = () => {
    if (ready) onSend();
  };
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: "flex-end" }}>
      <TextField
        multiline
        minRows={2}
        maxRows={8}
        fullWidth
        size="small"
        autoFocus={autoFocus}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
            e.preventDefault();
            send();
          }
        }}
        placeholder={`${placeholder} (Cmd/Ctrl+Enter sends)`}
        slotProps={{ htmlInput: { "aria-label": label, maxLength } }}
      />
      {actions}
      <Button
        variant="contained"
        endIcon={<SendOutlined />}
        disabled={!canSend || disabled}
        loading={sending}
        onClick={send}
        sx={{ flexShrink: 0 }}
      >
        {sendLabel}
      </Button>
    </Stack>
  );
}
