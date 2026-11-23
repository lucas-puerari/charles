"use client";

import Alert from "@mui/material/Alert";
import Snackbar, { type SnackbarCloseReason } from "@mui/material/Snackbar";
import { useSyncExternalStore } from "react";

import { currentToast, dismissToast, subscribeToasts } from "@/lib/toast";

/** How long a toast stays: an error, which you may want to read, longer than a success. */
export const TOAST_MS = { success: 4000, error: 8000 } as const;

/** The app's toast, bottom right; it hides by itself, on its close button, or when a newer one replaces it. */
export function Toaster() {
  const shown = useSyncExternalStore(subscribeToasts, currentToast, () => null);
  if (!shown) return null;
  const close = (_e?: unknown, reason?: SnackbarCloseReason) => {
    if (reason !== "clickaway") dismissToast(shown.id); // a click elsewhere on the page does not hide it
  };
  return (
    <Snackbar
      key={shown.id}
      open
      anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
      autoHideDuration={TOAST_MS[shown.severity]}
      onClose={close}
    >
      <Alert severity={shown.severity} variant="filled" onClose={() => close()} sx={{ width: "100%" }}>
        {shown.text}
      </Alert>
    </Snackbar>
  );
}
