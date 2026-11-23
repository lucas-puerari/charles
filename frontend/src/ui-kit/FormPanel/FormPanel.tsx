"use client";

import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import { useId, type ReactNode } from "react";

import { useDiscardChanges } from "../DiscardChanges";

import { PANEL_WIDTH, SidePanel } from "../SidePanel";

/**
 * A create/edit form in the side panel: title, fields, then Cancel and the submit button at the bottom.
 * Same contract as FormDialog; closing with unsaved changes asks first.
 */
export function FormPanel({
  title,
  overline,
  icon,
  onClose,
  onSubmit,
  canSubmit,
  submitting = false,
  dirty,
  submitLabel = "Save",
  allowUnchanged = false,
  size = "md",
  footerStart,
  children,
}: {
  title: string;
  overline?: ReactNode;
  icon?: ReactNode;
  onClose: () => void;
  onSubmit: () => void;
  canSubmit: boolean;
  submitting?: boolean;
  /** Whether the fields differ from what was loaded: Save stays off until they do. */
  dirty: boolean;
  submitLabel?: string;
  /** Submit is possible before any change (a form prefilled with something to run, not to save). */
  allowUnchanged?: boolean;
  /** Panel width: "lg" for long text such as a prompt. */
  size?: keyof typeof PANEL_WIDTH;
  /** An action of the thing being edited, on the left of the footer (e.g. run it now). */
  footerStart?: ReactNode;
  children: ReactNode;
}) {
  const formId = useId();
  // Nothing to save until something changed (a new form is dirty as soon as it is filled in).
  const unready = !canSubmit || (!dirty && !allowUnchanged);
  const disabled = unready || submitting;
  const discard = useDiscardChanges(dirty, onClose);
  const { confirming, confirmation } = discard;
  const requestClose = () => !submitting && discard.requestClose();
  return (
    <>
      <SidePanel
        open={!confirming}
        role="dialog"
        label={title}
        closeLabel="Close"
        onClose={requestClose}
        size={size}
        overline={overline}
        icon={icon}
        title={title}
        footer={
          <Stack direction="row" spacing={1} justifyContent="flex-end">
            {footerStart && <Box sx={{ mr: "auto" }}>{footerStart}</Box>}
            <Button onClick={requestClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" form={formId} variant="contained" disabled={unready} loading={submitting}>
              {submitLabel}
            </Button>
          </Stack>
        }
      >
        <form
          id={formId}
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            if (!disabled) onSubmit();
          }}
        >
          {/* Room for the floating label of the first field, which sits above its border. */}
          <Stack spacing={2.5} sx={{ pt: 1 }}>
            {children}
          </Stack>
        </form>
      </SidePanel>
      {confirmation}
    </>
  );
}
