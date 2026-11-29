"use client";

import FolderOutlined from "@mui/icons-material/FolderOutlined";
import HubOutlined from "@mui/icons-material/HubOutlined";
import InsightsOutlined from "@mui/icons-material/InsightsOutlined";
import HomeOutlined from "@mui/icons-material/HomeOutlined";
import KeyboardDoubleArrowLeft from "@mui/icons-material/KeyboardDoubleArrowLeft";
import MenuIcon from "@mui/icons-material/Menu";
import NotesOutlined from "@mui/icons-material/NotesOutlined";
import ScheduleOutlined from "@mui/icons-material/ScheduleOutlined";
import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import TerminalOutlined from "@mui/icons-material/TerminalOutlined";
import TuneOutlined from "@mui/icons-material/TuneOutlined";
import Badge from "@mui/material/Badge";
import Box from "@mui/material/Box";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Stack from "@mui/material/Stack";
import Toolbar from "@mui/material/Toolbar";
import Tooltip from "@mui/material/Tooltip";
import type { Theme } from "@mui/material/styles";
import { visuallyHidden } from "@mui/utils";
import Typography from "@mui/material/Typography";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { createContext, useContext, useState, useSyncExternalStore, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { ProviderStatus } from "@/components/ProviderStatus";
import { api } from "@/lib/api";
import { loadJson, saveJson } from "@/lib/inbox";
import { groupByMr, isInboxItem, refOf, sectionOf } from "@/lib/items";
import { missingOf, useSetupItems } from "@/lib/setup";
import { AttentionCount } from "@/ui-kit";

const TRIAGE = new Set(["author", "reviewer", "bots", "reply"]);

export const DRAWER_WIDTH = 232;
/** The desktop sidebar collapsed to its icons. */
export const COLLAPSED_WIDTH = 64;
const SIDEBAR_KEY = "charles.sidebar";

/** The menu by purpose: the daily work, what the agents do, then what they work with and how you work. */
const NAV_GROUPS = [
  {
    label: "Work",
    items: [
      { href: "/", label: "Home", icon: HomeOutlined },
      { href: "/sessions", label: "Sessions", icon: TerminalOutlined },
      { href: "/projects", label: "Projects", icon: FolderOutlined },
      { href: "/analytics", label: "Analytics", icon: InsightsOutlined },
    ],
  },
  {
    label: "Automation",
    items: [
      { href: "/prompts", label: "Prompts", icon: NotesOutlined },
      { href: "/agents", label: "Agents", icon: SmartToyOutlined },
      { href: "/schedule", label: "Schedules", icon: ScheduleOutlined },
    ],
  },
  {
    label: "Setup",
    items: [
      { href: "/integrations", label: "Integrations", icon: HubOutlined },
      { href: "/preferences", label: "Preferences", icon: TuneOutlined },
    ],
  },
];

const NAV = NAV_GROUPS.flatMap((g) => g.items);

export function isActive(pathname: string, href: string): boolean {
  const path = pathname.replace(/\/$/, "") || "/";
  return href === "/" ? path === "/" : path === href || path.startsWith(`${href}/`);
}

function useCounts() {
  const inbox = useQuery({ queryKey: ["inbox"], queryFn: api.inbox });
  const sessions = useQuery({ queryKey: ["sessions", "recent"], queryFn: () => api.sessions({ limit: 100 }) });
  // Only what needs you counts: triage items and sessions waiting for you, not tasks or delegated work.
  const waiting = inbox.data?.sessions.filter((s) => s.status !== "running").length ?? 0;
  // One per merge request, as the inbox shows them.
  const proposals = useQuery({ queryKey: ["proposals"], queryFn: api.proposals });
  const list = Array.isArray(proposals.data) ? proposals.data : [];
  const triaged = groupByMr((inbox.data?.items ?? []).filter(isInboxItem)).leads.filter((i) => TRIAGE.has(sectionOf(i)));
  // Decisions waiting for you count too, once per item: one on an item already counted adds nothing.
  const counted = new Set(triaged.map(refOf));
  const calls = inbox.data ? list.filter((p) => p.status === "open" && !counted.has(p.ref)).length : 0;
  const inboxCount = triaged.length + waiting + calls;
  const running = sessions.data?.items.filter((s) => s.activity !== "offline").length ?? 0;
  const counts: Record<string, number> & { "/": number } = { "/": inboxCount, "/sessions": running };
  return counts;
}

/** What needs setup, per setup page: shown in orange, apart from the work counters. */
function useSetupCounts(): Record<string, number> {
  const missing = missingOf(useSetupItems().items);
  return {
    "/integrations": missing.filter((i) => i.page === "integrations").length,
    "/preferences": missing.filter((i) => i.page === "preferences").length,
  };
}

/** Left edge of the menu icons: with a 20px icon it keeps them centered in the collapsed column, open or closed. */
const ICON_INSET = `${(COLLAPSED_WIDTH - 20) / 2}px`;

/** Fades text out as the column narrows; it stays in place and in the accessibility tree, so nothing moves. */
const fade = (hidden: boolean) => ({
  opacity: hidden ? 0 : 1,
  whiteSpace: "nowrap",
  transition: (t: Theme) => t.transitions.create("opacity", { duration: t.transitions.duration.shorter }),
});

function NavList({
  pathname,
  onNavigate,
  collapsed = false,
}: {
  pathname: string;
  onNavigate?: () => void;
  collapsed?: boolean;
}) {
  const counts = useCounts();
  const setup = useSetupCounts();
  return (
    <>
      <Toolbar disableGutters sx={{ pl: `${(COLLAPSED_WIDTH - 24) / 2}px`, gap: 1.25 }}>
        <Box
          aria-hidden
          sx={{
            width: 24,
            height: 24,
            flexShrink: 0,
            borderRadius: 1,
            bgcolor: "primary.main",
            color: "primary.contrastText",
            display: "grid",
            placeItems: "center",
            fontWeight: 700,
            fontSize: 14,
          }}
        >
          C
        </Box>
        <Typography variant="subtitle1" fontWeight={600} letterSpacing="-0.01em" sx={fade(collapsed)}>
          Charles
        </Typography>
      </Toolbar>
      <List component="nav" aria-label="Main" sx={{ px: 0, py: 1 }}>
        {NAV_GROUPS.map((group) => (
          <Box component="li" key={group.label} sx={{ listStyle: "none", "& + &": { mt: 1.5 } }}>
            <Box component="ul" sx={{ p: 0, m: 0, listStyle: "none" }} aria-label={group.label}>
              {/* The list carries the name; the heading only shows it. Collapsed it fades but keeps its height, so no item moves. */}
              <Typography
                component="li"
                aria-hidden
                variant="overline"
                color="text.disabled"
                sx={{ display: "block", px: ICON_INSET, lineHeight: 2.5, fontWeight: 600, letterSpacing: "0.08em", ...fade(collapsed) }}
              >
                {group.label}
              </Typography>
              {group.items.map(({ href, label, icon: Icon }) => {
                const active = isActive(pathname, href);
                const count = counts[href] ?? 0;
                const toSetUp = setup[href] ?? 0;
                return (
                  // Always rendered, active only when collapsed: the item is never remounted on toggle.
                  <Tooltip key={href} title={label} placement="right" disableHoverListener={!collapsed} disableFocusListener={!collapsed}>
                    <ListItemButton
                      component={Link}
                      href={href}
                      selected={active}
                      aria-current={active ? "page" : undefined}
                      onClick={onNavigate}
                      sx={{
                        // Each item spans the whole column, edge to edge; the icon keeps its place.
                        borderRadius: 0,
                        px: ICON_INSET,
                        py: 0.875,
                        color: "text.secondary",
                        "&:hover": { color: "text.primary" },
                        // The current page: ink text on a full-width grey band.
                        "&.Mui-selected, &.Mui-selected:hover": { bgcolor: "action.selected", color: "text.primary" },
                      }}
                    >
                      <ListItemIcon sx={{ minWidth: 36, color: "inherit" }}>
                        {/* Collapsed, the counter moves to the icon's corner. */}
                        <Badge
                          badgeContent={count || toSetUp}
                          max={99}
                          invisible={!collapsed || count + toSetUp === 0}
                          sx={{
                            "& .MuiBadge-badge": {
                              fontVariantNumeric: "tabular-nums",
                              fontSize: 10,
                              height: 16,
                              minWidth: 16,
                              px: 0.5,
                              bgcolor: toSetUp ? "background.paper" : "text.primary",
                              color: toSetUp ? "warning.main" : "background.default",
                              border: toSetUp ? 1 : 0,
                              borderColor: "divider",
                            },
                          }}
                        >
                          <Icon fontSize="small" />
                        </Badge>
                      </ListItemIcon>
                      <ListItemText
                        primary={label}
                        sx={{ my: 0, ...fade(collapsed) }}
                        slotProps={{ primary: { variant: "body2", fontWeight: active ? 600 : 400 } }}
                      />
                      {toSetUp > 0 && (
                        <Box component="span" aria-hidden={collapsed} sx={{ ml: "auto", display: "inline-flex", ...fade(collapsed) }}>
                          <AttentionCount count={toSetUp} />
                        </Box>
                      )}
                      {count > 0 && (
                        <Badge
                          badgeContent={count}
                          max={99}
                          aria-hidden={collapsed}
                          sx={{
                            // Flush with the item's right padding, the same edge for every counter.
                            ml: "auto",
                            ...fade(collapsed),
                            "& .MuiBadge-badge": {
                              fontVariantNumeric: "tabular-nums",
                              position: "static",
                              transform: "none",
                              border: 1,
                              borderColor: "divider",
                              color: "text.primary",
                            },
                          }}
                        />
                      )}
                    </ListItemButton>
                  </Tooltip>
                );
              })}
            </Box>
          </Box>
        ))}
      </List>
    </>
  );
}

/** Diameter of the collapse button; the header (MUI Toolbar) is 64px tall on desktop. */
const TOGGLE_SIZE = 24;
const HEADER_HEIGHT = 64;

/**
 * Round button straddling the sidebar's right border, level with the app title. Fixed like the drawer,
 * outside it because the drawer clips what overflows; it slides with the border.
 */
function CollapseToggle({ collapsed, width, onToggle }: { collapsed: boolean; width: number; onToggle: () => void }) {
  const label = collapsed ? "Expand menu" : "Collapse menu";
  return (
    <Tooltip title={label} placement="right">
      <IconButton
        aria-label={label}
        aria-expanded={!collapsed}
        onClick={onToggle}
        sx={{
          display: { xs: "none", md: "inline-flex" },
          position: "fixed",
          top: (HEADER_HEIGHT - TOGGLE_SIZE) / 2,
          left: width - TOGGLE_SIZE / 2,
          zIndex: (t) => t.zIndex.drawer + 1,
          width: TOGGLE_SIZE,
          height: TOGGLE_SIZE,
          p: 0,
          borderRadius: "50%",
          border: 1,
          borderColor: "divider",
          bgcolor: "background.paper",
          color: "text.secondary",
          "&:hover": { bgcolor: "background.paper", color: "text.primary", borderColor: "text.secondary" },
          transition: (t) => t.transitions.create(["left", "color", "border-color"], { duration: t.transitions.duration.shorter }),
          "@media (prefers-reduced-motion: reduce)": { transition: "none" },
        }}
      >
        <KeyboardDoubleArrowLeft
          sx={{
            fontSize: 14,
            transform: collapsed ? "rotate(180deg)" : "none",
            transition: (t) => t.transitions.create("transform", { duration: t.transitions.duration.shorter }),
          }}
        />
      </IconButton>
    </Tooltip>
  );
}

const sidebarListeners = new Set<() => void>();

/**
 * Whether the desktop sidebar is collapsed, remembered per browser. The server snapshot (expanded) keeps the
 * static page and the first client render identical; the saved choice applies right after hydration.
 */
function useSidebarCollapsed(): [boolean, () => void] {
  const collapsed = useSyncExternalStore(
    (onChange) => {
      sidebarListeners.add(onChange);
      return () => sidebarListeners.delete(onChange);
    },
    () => loadJson(SIDEBAR_KEY, { collapsed: false }).collapsed,
    () => false,
  );
  const toggle = () => {
    saveJson(SIDEBAR_KEY, { collapsed: !collapsed });
    sidebarListeners.forEach((notify) => notify());
  };
  return [collapsed, toggle];
}

// The Shell's title row, where a page's actions go; undefined outside a Shell (a page rendered alone, in tests).
const PageActionsSlot = createContext<HTMLElement | null | undefined>(undefined);

/** Controls a page puts on its title row, right-aligned. Outside a Shell they render in place. */
export function PageActions({ children }: { children: ReactNode }) {
  const slot = useContext(PageActionsSlot);
  if (slot === undefined) return children;
  return slot ? createPortal(children, slot) : null;
}

/** Height of the title row: the tallest control a page puts there (a small toggle group, the menu button). */
const TITLE_ROW_HEIGHT = 40;

/** The page title, its status and actions, then the page. Holds the actions slot so filling it re-renders only this. */
function TitledPage({ title, status, onOpenMenu, children }: { title: string; status: ReactNode; onOpenMenu: () => void; children: ReactNode }) {
  const [actionsSlot, setActionsSlot] = useState<HTMLElement | null>(null);
  return (
    <Box>
      {/* The page title sits in the page itself, with no bar around it. */}
      {/* Flex gap, not margins: the menu button is hidden on desktop and must not push the title right. */}
      {/* A fixed height (the menu button's, 40px): a page's actions never make the row taller, so every page starts at the same line. */}
      <Stack direction="row" alignItems="center" spacing={1} useFlexGap sx={{ mb: 3, minHeight: TITLE_ROW_HEIGHT }}>
        <IconButton edge="start" aria-label="Open menu" onClick={onOpenMenu} sx={{ display: { md: "none" } }}>
          <MenuIcon />
        </IconButton>
        <Typography variant="h5" component="h1" fontWeight={600}>
          {title}
        </Typography>
        {status}
        {/* Hidden while empty: its auto margin would split the row's free space with the status's, centring it. */}
        <Box ref={setActionsSlot} sx={{ ml: "auto", display: "flex", alignItems: "center", gap: 1, "&:empty": { display: "none" } }} />
      </Stack>
      <PageActionsSlot.Provider value={actionsSlot}>{children}</PageActionsSlot.Provider>
    </Box>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, toggleCollapsed] = useSidebarCollapsed();
  const current = NAV.find((n) => isActive(pathname, n.href));
  const counts = useCounts();
  const needsYou = counts["/"];
  const paper = { width: DRAWER_WIDTH, boxSizing: "border-box", bgcolor: "background.paper", borderRight: 1, borderColor: "divider" };
  const width = collapsed ? COLLAPSED_WIDTH : DRAWER_WIDTH;
  const slide = {
    transition: (t: Theme) => t.transitions.create("width", { duration: t.transitions.duration.shorter }),
    "@media (prefers-reduced-motion: reduce)": { transition: "none", "& *": { transition: "none !important" } },
  };

  return (
    <Box sx={{ display: "flex", minHeight: "100vh", bgcolor: "background.default" }}>
      {/* Once, here: the menu is mounted twice (phone and desktop) and would announce it twice. */}
      <Box role="status" aria-live="polite" sx={visuallyHidden}>
        {needsYou > 0 ? `${needsYou} ${needsYou === 1 ? "item needs" : "items need"} you` : ""}
      </Box>

      <Box component="aside" sx={{ width: { md: width }, flexShrink: { md: 0 }, ...slide }}>
        <Drawer
          variant="temporary"
          open={mobileOpen}
          onClose={() => setMobileOpen(false)}
          ModalProps={{ keepMounted: true }}
          sx={{ display: { xs: "block", md: "none" }, "& .MuiDrawer-paper": paper }}
        >
          <NavList pathname={pathname} onNavigate={() => setMobileOpen(false)} />
        </Drawer>
        <Drawer
          variant="permanent"
          open
          sx={{ display: { xs: "none", md: "block" }, "& .MuiDrawer-paper": { ...paper, width, overflowX: "hidden", ...slide } }}
        >
          <NavList pathname={pathname} collapsed={collapsed} />
        </Drawer>
        <CollapseToggle collapsed={collapsed} width={width} onToggle={toggleCollapsed} />
      </Box>

      <Box component="main" sx={{ flexGrow: 1, minWidth: 0, px: { xs: 2, md: 4 }, py: 3 }}>
        {/* Pages use the whole width next to the menu: tables fill it, card grids add columns. */}
        <TitledPage title={current?.label ?? "Charles"} status={current?.href === "/" && <ProviderStatus />} onOpenMenu={() => setMobileOpen(true)}>
          {children}
        </TitledPage>
      </Box>
    </Box>
  );
}
