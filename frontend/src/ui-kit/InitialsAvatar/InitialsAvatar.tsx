"use client";

import Avatar from "@mui/material/Avatar";
import AvatarGroup from "@mui/material/AvatarGroup";
import Tooltip from "@mui/material/Tooltip";

import { initials } from "@/lib/format";

/** A person as a circle with their initials; the name on hover and for screen readers. Neutral: color marks state. */
export function InitialsAvatar({ name, size = 22 }: { name: string; size?: number }) {
  return (
    <Tooltip title={name}>
      <Avatar
        role="img"
        aria-label={name}
        sx={{ width: size, height: size, fontSize: size * 0.45, fontWeight: 600, bgcolor: "action.selected", color: "text.primary" }}
      >
        {initials(name)}
      </Avatar>
    </Tooltip>
  );
}

/** Several people as overlapping circles: the first ``max``, then "+N" for the rest. */
export function AvatarStack({ names, max = 3, size = 22 }: { names: string[]; max?: number; size?: number }) {
  return (
    <AvatarGroup
      max={max}
      slotProps={{ surplus: { sx: { width: size, height: size, fontSize: size * 0.45 } } }}
      // AvatarGroup lays its circles out in reverse, which pushes them to the right: start them on the left.
      sx={{ justifyContent: "flex-end", "& .MuiAvatar-root": { borderWidth: 1 } }}
    >
      {names.map((n, i) => (
        // Two people may share a name: the position keeps their keys apart.
        <InitialsAvatar key={`${i}:${n}`} name={n} size={size} />
      ))}
    </AvatarGroup>
  );
}
