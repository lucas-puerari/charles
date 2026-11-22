"use client";

import ListItemText from "@mui/material/ListItemText";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";

import { snoozePresets } from "@/lib/inbox";

/** Snooze presets (local time) anchored to a row or button. */
export function SnoozeMenu({
  anchor,
  onPick,
  onClose,
  now,
}: {
  anchor: HTMLElement | null;
  onPick: (until: Date) => void;
  onClose: () => void;
  now?: Date;
}) {
  const presets = snoozePresets(now);
  return (
    <Menu anchorEl={anchor} open={anchor !== null} onClose={onClose}>
      {presets.map((p) => (
        <MenuItem
          key={p.label}
          onClick={() => {
            onClose();
            onPick(p.until);
          }}
        >
          <ListItemText
            primary={p.label}
            secondary={p.until.toLocaleString(undefined, { weekday: "short", hour: "2-digit", minute: "2-digit" })}
          />
        </MenuItem>
      ))}
    </Menu>
  );
}
