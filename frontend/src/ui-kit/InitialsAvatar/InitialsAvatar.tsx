"use client";

import Avatar from "@mui/material/Avatar";
import AvatarGroup from "@mui/material/AvatarGroup";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";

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
      sx={{ "& .MuiAvatar-root": { borderWidth: 1 } }}
    >
      {names.map((n) => (
        <InitialsAvatar key={n} name={n} size={size} />
      ))}
    </AvatarGroup>
  );
}

/** People one after the other, each as a circle with their initials and their name. */
export function PeopleList({ names }: { names: string[] }) {
  return (
    <Stack direction="row" flexWrap="wrap" columnGap={1.5} rowGap={0.5}>
      {names.map((n) => (
        <Stack key={n} direction="row" spacing={0.75} alignItems="center">
          <InitialsAvatar name={n} size={20} />
          <Typography variant="body2" component="span">
            {n}
          </Typography>
        </Stack>
      ))}
    </Stack>
  );
}
