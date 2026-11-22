"use client";

import CheckCircle from "@mui/icons-material/CheckCircle";
import ErrorOutline from "@mui/icons-material/ErrorOutline";
import Avatar from "@mui/material/Avatar";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import CardActions from "@mui/material/CardActions";
import CardContent from "@mui/material/CardContent";
import Chip from "@mui/material/Chip";
import Divider from "@mui/material/Divider";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

export type Tone = "success" | "warning" | "default";

export interface CardStatus { label: string; tone: Tone }

/** Whether a card's checklist is met: every card that has requirements reports it with these same two words. */
export function readiness(ready: boolean): CardStatus {
  return ready ? { label: "Ready", tone: "success" } : { label: "Needs setup", tone: "warning" };
}

/** The on/off control of a card, shown in the header next to the status it changes. */
export interface CardToggle {
  checked: boolean;
  onChange: (checked: boolean) => void;
  /** Accessible name of the switch. */
  label: string;
  disabled?: boolean;
  /** Why the switch cannot be used yet, shown on hover while disabled. */
  hint?: string;
}

function HeaderSwitch({ checked, onChange, label, disabled = false, hint }: CardToggle) {
  const control = (
    <Switch
      size="small"
      checked={checked}
      disabled={disabled}
      onChange={(e) => onChange(e.target.checked)}
      slotProps={{ input: { "aria-label": label } }}
    />
  );
  if (!disabled || !hint) return control;
  // A disabled input fires no pointer events: the wrapper carries the tooltip.
  return (
    <Tooltip title={hint}>
      <Box component="span" sx={{ display: "inline-flex" }}>
        {control}
      </Box>
    </Tooltip>
  );
}

/** One line of a checklist: a green check when met, an orange mark with what to do when not. */
export function Requirement({ ok, children }: { ok: boolean; children: ReactNode }) {
  return (
    <Stack direction="row" spacing={1} alignItems="flex-start">
      {ok ? (
        <CheckCircle fontSize="small" color="success" aria-label="ok" />
      ) : (
        <ErrorOutline fontSize="small" color="warning" aria-label="missing" />
      )}
      <Typography variant="body2" component="div" sx={{ minWidth: 0, flex: 1 }}>
        {children}
      </Typography>
    </Stack>
  );
}

/** Inline monospace: commands, paths, environment variables. */
export function Code({ children }: { children: ReactNode }) {
  return (
    <Box component="code" sx={{ fontFamily: "monospace", fontSize: 12, px: 0.5, borderRadius: 0.5, bgcolor: "action.hover" }}>
      {children}
    </Box>
  );
}

/** A titled group of fields inside a card. */
export function CardSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Box component="section" sx={{ mt: 2.5 }}>
      <Typography variant="overline" color="text.secondary" component="h4" sx={{ display: "block", lineHeight: 2 }}>
        {title}
      </Typography>
      {/* mt leaves room for the floating label of a first field. */}
      <Stack spacing={1.5} sx={{ mt: 1.25 }}>
        {children}
      </Stack>
    </Box>
  );
}

/**
 * The card every setting uses, laid out the same way everywhere:
 * - header: icon, title, a subtitle, the switch on cards that can be turned on and off, then the status chip
 *   (last, so every card's chip lines up at the right edge);
 * - a short description;
 * - the checklist of what is needed, when the card has requirements (its status is then `readiness`);
 * - fields, always inside titled `CardSection`s, saved as soon as they change: no Save buttons;
 * - a footer, only when there is something to do: context on the left, actions on the right.
 */
export function SettingsCard({
  icon,
  title,
  subtitle,
  status,
  toggle,
  description,
  checks,
  children,
  footerStart,
  footerEnd,
  label,
}: {
  icon: ReactNode;
  title: string;
  /** Accessible name when the title alone is ambiguous (two "Notion" cards); defaults to the title. */
  label?: string;
  subtitle?: ReactNode;
  /** Left out on cards with no state to report (a profile is always set, to a default at worst). */
  status?: CardStatus;
  toggle?: CardToggle;
  description?: ReactNode;
  checks?: ReactNode;
  children?: ReactNode;
  footerStart?: ReactNode;
  footerEnd?: ReactNode;
}) {
  const filled = status !== undefined && status.tone !== "default";
  return (
    <Card variant="outlined" component="article" aria-label={label ?? title} sx={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <CardContent sx={{ flex: 1 }}>
        <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1.5 }}>
          <Avatar variant="rounded" sx={{ bgcolor: "action.hover", color: "text.primary", width: 40, height: 40 }}>
            {icon}
          </Avatar>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography fontWeight={600} component="h3">
              {title}
            </Typography>
            {subtitle && (
              <Typography variant="caption" color="text.secondary" component="div">
                {subtitle}
              </Typography>
            )}
          </Box>
          {toggle && <HeaderSwitch {...toggle} />}
          {status && <Chip size="small" label={status.label} color={status.tone} variant={filled ? "filled" : "outlined"} />}
        </Stack>
        {description && (
          <Typography variant="body2" color="text.secondary">
            {description}
          </Typography>
        )}
        {checks && (
          <Stack spacing={1} sx={{ mt: 2 }}>
            {checks}
          </Stack>
        )}
        {children}
      </CardContent>
      {[footerStart, footerEnd].some(Boolean) && (
        <>
          <Divider />
          <CardActions sx={{ px: 2, minHeight: 52, justifyContent: "space-between", flexWrap: "wrap", gap: 1 }}>
            <Box>{footerStart}</Box>
            <Stack direction="row" spacing={1} alignItems="center">
              {footerEnd}
            </Stack>
          </CardActions>
        </>
      )}
    </Card>
  );
}
