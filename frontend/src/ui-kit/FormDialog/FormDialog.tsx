"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Stack from "@mui/material/Stack";
import type { ReactNode } from "react";

import { useDiscardChanges } from "../DiscardChanges";

/**
 * The shell of every create/edit dialog: title, server error, fields, Cancel and a submit button.
 * The form submits on Enter in a single-line field, so ``canSubmit`` must say when it is valid.
 */
export function FormDialog({
  title,
  onClose,
  onSubmit,
  canSubmit,
  submitting,
  error,
  dirty = false,
  submitLabel = "Save",
  maxWidth = "sm",
  children,
}: {
  title: string;
  onClose: () => void;
  onSubmit: () => void;
  canSubmit: boolean;
  submitting?: boolean;
  error?: Error | null;
  dirty?: boolean;
  submitLabel?: string;
  maxWidth?: "xs" | "sm" | "md" | "lg";
  children: ReactNode;
}) {
  const disabled = !canSubmit || Boolean(submitting);
  const { requestClose, confirming, confirmation } = useDiscardChanges(dirty, onClose);
  return (
    <>
      <Dialog open={!confirming} onClose={requestClose} fullWidth maxWidth={maxWidth}>
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            if (!disabled) onSubmit();
          }}
        >
          <DialogTitle>{title}</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              {error && <Alert severity="error">{error.message}</Alert>}
              {children}
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={requestClose}>Cancel</Button>
            <Button type="submit" variant="contained" disabled={disabled}>
              {submitLabel}
            </Button>
          </DialogActions>
        </form>
      </Dialog>
      {confirmation}
    </>
  );
}
