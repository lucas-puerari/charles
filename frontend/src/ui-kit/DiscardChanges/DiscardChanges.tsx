"use client";

import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";

/** Keep a form open when its user tries to dismiss unsaved changes. */
export function useDiscardChanges(dirty: boolean, onClose: () => void) {
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const requestClose = () => {
    if (dirty) setConfirming(true);
    else onClose();
  };

  const confirmation = (
    <Dialog open={confirming} onClose={() => setConfirming(false)} aria-labelledby="discard-changes-title">
      <DialogTitle id="discard-changes-title">Discard unsaved changes?</DialogTitle>
      <DialogContent>
        <Typography variant="body2">Your changes will be lost.</Typography>
      </DialogContent>
      <DialogActions>
        <Button onClick={() => setConfirming(false)}>Keep editing</Button>
        <Button color="error" variant="contained" onClick={onClose}>Discard</Button>
      </DialogActions>
    </Dialog>
  );

  return { requestClose, confirming, confirmation };
}
