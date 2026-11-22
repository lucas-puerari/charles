"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

/** Ask before an action that cannot be undone: what will happen, Cancel, and the action in its color. */
export function ConfirmDialog({
  open = true,
  title,
  children,
  confirmLabel,
  color = "primary",
  busy = false,
  error,
  onConfirm,
  onClose,
}: {
  open?: boolean;
  title: ReactNode;
  children: ReactNode;
  confirmLabel: string;
  color?: "primary" | "error" | "success" | "warning";
  /** While the action runs: both buttons are disabled and the dialog does not close. */
  busy?: boolean;
  error?: Error | null;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Dialog open={open} onClose={() => !busy && onClose()}>
      <DialogTitle>{title}</DialogTitle>
      <DialogContent>
        {error && (
          <Alert severity="error" sx={{ mb: 1 }}>
            {error.message}
          </Alert>
        )}
        <Typography variant="body2" component="div">
          {children}
        </Typography>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button color={color} variant="contained" disabled={busy} onClick={onConfirm}>
          {confirmLabel}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
