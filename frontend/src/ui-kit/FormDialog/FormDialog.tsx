"use client";

import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Stack from "@mui/material/Stack";
import type { ReactNode } from "react";

import { useDiscardChanges } from "../DiscardChanges";

/**
 * The shell of every create/edit dialog: title, fields, Cancel and a submit button.
 * The form submits on Enter in a single-line field, so ``canSubmit`` must say when it is valid.
 * While ``submitting`` the submit button spins and the dialog stays; how it ended is a toast (the query client's).
 */
export function FormDialog({
  title,
  onClose,
  onSubmit,
  canSubmit,
  submitting = false,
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
  dirty?: boolean;
  submitLabel?: string;
  maxWidth?: "xs" | "sm" | "md" | "lg";
  children: ReactNode;
}) {
  const disabled = !canSubmit || submitting;
  const discard = useDiscardChanges(dirty, onClose);
  const { confirming, confirmation } = discard;
  const requestClose = () => !submitting && discard.requestClose();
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
              {children}
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={requestClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" variant="contained" disabled={!canSubmit} loading={submitting}>
              {submitLabel}
            </Button>
          </DialogActions>
        </form>
      </Dialog>
      {confirmation}
    </>
  );
}
