"use client";

import Close from "@mui/icons-material/Close";
import KeyboardArrowDown from "@mui/icons-material/KeyboardArrowDown";
import KeyboardArrowUp from "@mui/icons-material/KeyboardArrowUp";
import Avatar from "@mui/material/Avatar";
import Box from "@mui/material/Box";
import Divider from "@mui/material/Divider";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useState, type ReactNode, type Ref } from "react";

export const PANEL_WIDTH = { md: 520, lg: 760 } as const;

/** Moving through the list the panel was opened from, without closing it. */
export interface PanelNav {
  onPrev?: () => void;
  onNext?: () => void;
}

export interface PanelTab {
  value: string;
  label: string;
}

/**
 * The side panel every detail view uses: it slides over the page from the right and closes with the
 * close button, Escape or a click outside. Header (icon, overline, title, chips, quick actions,
 * previous/next), optional main actions, tabs and a toolbar, then a scrolling body and a footer.
 */
export function SidePanel({
  open = true,
  onClose,
  onClosing,
  label,
  closeLabel,
  icon,
  overline,
  title,
  chips,
  headerActions,
  actions,
  nav,
  tabs,
  tab,
  onTab,
  toolbar,
  children,
  footer,
  size = "md",
  bodyRole,
  bodyLabel,
  bodyRef,
  role = "region",
}: {
  open?: boolean;
  onClose: () => void;
  /** Called as soon as closing starts, before the exit animation. */
  onClosing?: () => void;
  /** Accessible name of the panel, e.g. "Item details". */
  label: string;
  /** Accessible name of the close button; defaults to "Close". */
  closeLabel?: string;
  icon?: ReactNode;
  overline?: ReactNode;
  title: ReactNode;
  chips?: ReactNode;
  /** Small icon buttons next to close (open elsewhere, copy). */
  headerActions?: ReactNode;
  /** The main buttons, under the title. */
  actions?: ReactNode;
  nav?: PanelNav;
  tabs?: PanelTab[];
  tab?: string;
  onTab?: (value: string) => void;
  /** Controls above the body that stay put while it scrolls (search, switches). */
  toolbar?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  size?: keyof typeof PANEL_WIDTH;
  bodyRole?: string;
  bodyLabel?: string;
  /** The scrolling body, e.g. to scroll it to its end. */
  bodyRef?: Ref<HTMLDivElement>;
  /** "dialog" for a form, so it is announced and found like one. */
  role?: "region" | "dialog";
}) {
  // Closing slides the panel out first; the caller hears about it once it is off screen.
  // It stays hidden until the caller unmounts it, which can lag behind (a router navigation), so it never
  // flashes back in. A caller that keeps it (unsaved changes to confirm) hides it with `open`, which
  // clears `closing` so it can show it again.
  const [closing, setClosing] = useState(false);
  if (closing && !open) setClosing(false);
  const close = () => {
    onClosing?.();
    setClosing(true);
  };
  return (
    <Drawer
      anchor="right"
      open={open && !closing}
      onClose={close}
      slotProps={{
        transition: {
          // Callers mount the panel already open, which MUI does not animate by default: slide in anyway.
          appear: true,
          onExited: () => {
            if (closing) onClose();
          },
        },
        paper: {
          sx: {
            width: { xs: "100%", sm: PANEL_WIDTH[size] },
            borderLeft: 1,
            borderColor: "divider",
          },
        },
      }}
    >
      <Stack
        component="section"
        role={role}
        aria-label={label}
        sx={{ height: "100%" }}
      >
        <Box sx={{ px: 2.5, pt: 2, pb: actions ? 2 : 1.5 }}>
          <Stack direction="row" spacing={1} alignItems="center">
            {icon && (
              <Avatar
                variant="rounded"
                sx={{
                  width: 32,
                  height: 32,
                  bgcolor: "action.hover",
                  color: "text.primary",
                }}
              >
                {icon}
              </Avatar>
            )}
            <Typography
              variant="overline"
              color="text.secondary"
              noWrap
              sx={{ flex: 1, minWidth: 0, lineHeight: 1.6 }}
            >
              {overline}
            </Typography>
            {nav && (
              <Stack direction="row" alignItems="center">
                <Tooltip title="Previous">
                  <span>
                    <IconButton
                      size="small"
                      aria-label="Previous"
                      disabled={!nav.onPrev}
                      onClick={nav.onPrev}
                    >
                      <KeyboardArrowUp fontSize="small" />
                    </IconButton>
                  </span>
                </Tooltip>
                <Tooltip title="Next">
                  <span>
                    <IconButton
                      size="small"
                      aria-label="Next"
                      disabled={!nav.onNext}
                      onClick={nav.onNext}
                    >
                      <KeyboardArrowDown fontSize="small" />
                    </IconButton>
                  </span>
                </Tooltip>
              </Stack>
            )}
            {headerActions}
            <Tooltip title="Close (Esc)">
              <IconButton
                size="small"
                aria-label={closeLabel ?? "Close"}
                onClick={close}
              >
                <Close fontSize="small" />
              </IconButton>
            </Tooltip>
          </Stack>
          <Typography
            variant="h6"
            component="h2"
            sx={{ mt: 1, lineHeight: 1.3, overflowWrap: "anywhere" }}
          >
            {title}
          </Typography>
          {chips && (
            <Stack
              direction="row"
              spacing={0.75}
              useFlexGap
              flexWrap="wrap"
              sx={{ mt: 1.25 }}
            >
              {chips}
            </Stack>
          )}
          {actions && (
            <Stack
              direction="row"
              spacing={1}
              useFlexGap
              flexWrap="wrap"
              alignItems="center"
              sx={{ mt: 2 }}
            >
              {actions}
            </Stack>
          )}
        </Box>
        {tabs && (
          <Tabs
            value={tab}
            onChange={(_e, v: string) => onTab?.(v)}
            sx={{
              px: 1.5,
              minHeight: 40,
              borderBottom: 1,
              borderColor: "divider",
            }}
          >
            {tabs.map((t) => (
              <Tab
                key={t.value}
                value={t.value}
                label={t.label}
                sx={{ minHeight: 40, textTransform: "none" }}
              />
            ))}
          </Tabs>
        )}
        {toolbar && (
          <Box
            sx={{ px: 2.5, py: 1.25, borderBottom: 1, borderColor: "divider" }}
          >
            <Stack
              direction="row"
              spacing={1}
              alignItems="center"
              useFlexGap
              flexWrap="wrap"
            >
              {toolbar}
            </Stack>
          </Box>
        )}
        {!tabs && !toolbar && <Divider />}
        <Box
          ref={bodyRef}
          role={bodyRole}
          aria-label={bodyLabel}
          sx={{
            flex: 1,
            overflow: "auto",
            px: 2.5,
            py: 2,
            "& > section:first-of-type": { mt: 0 },
          }}
        >
          {children}
        </Box>
        {footer && (
          <>
            <Divider />
            <Box sx={{ px: 2.5, py: 1.25 }}>{footer}</Box>
          </>
        )}
      </Stack>
    </Drawer>
  );
}
