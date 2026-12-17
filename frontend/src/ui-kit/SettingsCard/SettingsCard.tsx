"use client";

import CheckCircle from "@mui/icons-material/CheckCircle";
import ErrorOutline from "@mui/icons-material/ErrorOutlineOutlined";
import ExpandLess from "@mui/icons-material/ExpandLess";
import ExpandMore from "@mui/icons-material/ExpandMore";
import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import Refresh from "@mui/icons-material/Refresh";
import Avatar from "@mui/material/Avatar";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActions from "@mui/material/CardActions";
import CardContent from "@mui/material/CardContent";
import Chip from "@mui/material/Chip";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";

export type Tone = "success" | "warning" | "default";

export interface CardStatus { label: string; tone: Tone }

/** Whether a card's checklist is met: every card that has requirements reports it with these same two words. */
export function readiness(ready: boolean): CardStatus {
  return ready ? { label: "Ready", tone: "success" } : { label: "Needs setup", tone: "warning" };
}

/** A card switched off, or with nothing chosen: a choice, not a problem, so it is grey. */
export const OFF: CardStatus = { label: "Off", tone: "default" };

/** The chip of a setting's state: Ready, Needs setup or Off, the only three words a card's chip says. */
export function stateStatus(state: "ready" | "missing" | "off"): CardStatus {
  return state === "off" ? OFF : readiness(state === "ready");
}

/** The card a link pointed to (``?card=``): it is scrolled into view and outlined. */
export const FocusedCardContext = createContext<string | null>(null);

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

/**
 * One line of a checklist: a green check when met, an orange mark with what to do when not.
 * `detail` (a path, say) shows on hover, so a met line stays short.
 */
export function Requirement({ ok, children, detail }: { ok: boolean; children: ReactNode; detail?: ReactNode }) {
  const text = detail ? (
    <Tooltip title={detail}>
      <Box component="span" tabIndex={0} sx={{ borderBottom: 1, borderBottomStyle: "dotted", borderColor: "text.disabled", cursor: "help" }}>
        {children}
      </Box>
    </Tooltip>
  ) : (
    children
  );
  return (
    <Stack direction="row" spacing={1} sx={{ alignItems: "flex-start" }}>
      {ok ? (
        <CheckCircle fontSize="small" color="success" aria-label="ok" />
      ) : (
        <ErrorOutline fontSize="small" color="warning" aria-label="missing" />
      )}
      <Typography variant="body2" component="div" sx={{ minWidth: 0, flex: 1 }}>
        {text}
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

/**
 * A titled group of fields inside a card. With a `summary` from the start, the fields are folded behind it (what
 * they are set to, in one line) until you open them: set once, they need no room. Without one they show.
 */
export function CardSection({ title, children, summary }: { title: string; children: ReactNode; summary?: ReactNode }) {
  // Folded only if already set when the card mounts: fields being filled in never vanish mid-way.
  const [open, setOpen] = useState(summary === undefined);
  const folded = summary !== undefined && !open;
  return (
    <Box component="section" aria-label={title} sx={{ mt: 2.5 }}>
      <Stack
        direction="row"
        sx={{ alignItems: "center", minHeight: 24 }}>
        <Typography
          variant="overline"
          component="h4"
          sx={{ color: "text.secondary", display: "block", lineHeight: 2, flex: 1 }}>
          {title}
        </Typography>
        {summary !== undefined && (
          <Button
            size="small"
            onClick={() => setOpen(!open)}
            aria-expanded={open}
            endIcon={open ? <ExpandLess /> : <ExpandMore />}
            sx={{ py: 0, minHeight: 24, color: "text.secondary" }}
          >
            {open ? "Done" : "Change"}
          </Button>
        )}
      </Stack>
      {folded ? (
        <Typography
          variant="body2"
          sx={{ color: "text.secondary", mt: 0.5 }}>
          {summary}
        </Typography>
      ) : (
        // mt leaves room for the floating label of a first field.
        <Stack spacing={1.5} sx={{ mt: 1.25 }}>
          {children}
        </Stack>
      )}
    </Box>
  );
}

/** Check a card's requirements again: a plain button while one is unmet, a quiet icon otherwise. */
function CheckAgain({ onCheck, checking, quiet }: { onCheck: () => void; checking: boolean; quiet: boolean }) {
  if (!quiet) {
    return (
      <Button size="small" onClick={onCheck} loading={checking}>
        Check again
      </Button>
    );
  }
  return (
    <Tooltip title="Check again">
      <span>
        <IconButton size="small" aria-label="Check again" onClick={onCheck} disabled={checking}>
          <Refresh fontSize="small" />
        </IconButton>
      </span>
    </Tooltip>
  );
}

/**
 * The card every setting uses, laid out the same way everywhere:
 * - header: icon, title, a subtitle, the switch on cards that can be turned on and off, then the status chip
 *   (last, so every card's chip lines up at the right edge);
 * - a short description;
 * - the checklist of what is needed, when the card has requirements (its status is then `readiness`);
 * - fields, always inside titled `CardSection`s, saved as soon as they change: no Save buttons;
 * - a footer, only when there is something to do: the setup guide and context on the left, actions on the right,
 *   "Check again" last (a quiet icon unless something needs setup).
 *
 * `id` lets a link open the page on this card (``?card=``): it is then scrolled to and outlined.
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
  id,
  guide,
  onCheck,
  checking = false,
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
  id?: string;
  /** The official install or sign-in guide, linked as "Setup guide" at the footer's left. */
  guide?: string;
  /** Reads the requirements again: "Check again" at the footer's right. */
  onCheck?: () => void;
  checking?: boolean;
}) {
  const filled = status !== undefined && status.tone !== "default";
  const focusedId = useContext(FocusedCardContext);
  const focused = focusedId !== null && focusedId === id;
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (focused) ref.current?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [focused]);
  const hasFooter = [footerStart, footerEnd, guide, onCheck].some(Boolean);
  return (
    <Card
      ref={ref}
      id={id}
      variant="outlined"
      component="article"
      aria-label={label ?? title}
      aria-current={focused ? "true" : undefined}
      sx={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        scrollMarginTop: 16,
        ...(focused && { borderColor: "primary.main", boxShadow: (t) => `0 0 0 1px ${t.palette.primary.main}` }),
      }}
    >
      <CardContent sx={{ flex: 1 }}>
        <Stack
          direction="row"
          spacing={1.5}
          sx={{ alignItems: "center", mb: 1.5 }}>
          <Avatar variant="rounded" sx={{ bgcolor: "action.hover", color: "text.primary", width: 40, height: 40 }}>
            {icon}
          </Avatar>
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography component="h3" sx={{ fontWeight: 600 }}>
              {title}
            </Typography>
            {subtitle && (
              <Typography variant="caption" component="div" sx={{ color: "text.secondary" }}>
                {subtitle}
              </Typography>
            )}
          </Box>
          {toggle && <HeaderSwitch {...toggle} />}
          {status && <Chip size="small" label={status.label} color={status.tone} variant={filled ? "filled" : "outlined"} />}
        </Stack>
        {description && (
          <Typography variant="body2" sx={{ color: "text.secondary" }}>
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
      {hasFooter && (
        <>
          <Divider />
          <CardActions sx={{ px: 2, minHeight: 52, justifyContent: "space-between", flexWrap: "wrap", gap: 1 }}>
            <Stack direction="row" spacing={1.5} sx={{ alignItems: "center" }}>
              {guide && (
                <Button
                  size="small"
                  href={guide}
                  target="_blank"
                  rel="noopener noreferrer"
                  endIcon={<OpenInNewOutlined sx={{ fontSize: 14 }} />}
                >
                  Setup guide
                </Button>
              )}
              {footerStart}
            </Stack>
            <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
              {footerEnd}
              {onCheck && <CheckAgain onCheck={onCheck} checking={checking} quiet={status?.tone !== "warning"} />}
            </Stack>
          </CardActions>
        </>
      )}
    </Card>
  );
}
