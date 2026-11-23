"use client";

import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

/**
 * Ask before an action that cannot be undone: what will happen, Cancel, and the action in its color.
 * While it runs the action's button spins and the dialog stays; how it ended is a toast (the query client's).
 */
export function ConfirmDialog({
  open = true,
  title,
  children,
  confirmLabel,
  color = "primary",
  busy = false,
  onConfirm,
  onClose,
}: {
  open?: boolean;
  title: ReactNode;
  children: ReactNode;
  confirmLabel: string;
  color?: "primary" | "error" | "success" | "warning";
  /** While the action runs: its button spins, Cancel is off and the dialog does not close. */
  busy?: boolean;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Dialog open={open} onClose={() => !busy && onClose()}>
      <DialogTitle>{title}</DialogTitle>
      <DialogContent>
        <Typography variant="body2" component="div">
          {children}
        </Typography>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button color={color} variant="contained" loading={busy} onClick={onConfirm}>
          {confirmLabel}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
