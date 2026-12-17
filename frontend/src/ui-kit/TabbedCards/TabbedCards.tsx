"use client";

import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";

import { FocusedCardContext } from "@/ui-kit/SettingsCard";

export interface CardTab {
  /** Unique within the page: it also builds the tab and panel ids, and names the tab in the URL (``?tab=``). */
  value: string;
  label: string;
  /** The tab's cards, laid out on the shared grid. */
  cards: ReactNode;
  /** Shown above the cards, full width (an error, a hint). */
  notice?: ReactNode;
  /** How many of its cards need setup: an orange count next to the label, so a problem shows from any tab. */
  attention?: number;
}

/** The cards of a page or tab, on the same grid everywhere. */
export function CardGrid({ children }: { children: ReactNode }) {
  return (
    <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", md: "repeat(2, 1fr)", xl: "repeat(3, 1fr)" } }}>
      {children}
    </Box>
  );
}

/** Outlines and scrolls to the card the URL names (``?card=``), anywhere inside. */
export function FocusedCards({ children }: { children: ReactNode }) {
  const card = useSearchParams().get("card");
  return <FocusedCardContext.Provider value={card}>{children}</FocusedCardContext.Provider>;
}

/**
 * A count of what needs setup: shaped like the menu's counters (a round badge with a thin border), its number in
 * orange. The same on tabs, in the menu and in the summary.
 */
export function AttentionCount({ count }: { count: number }) {
  return (
    <Box
      component="span"
      aria-label={`, ${count} to set up`}
      sx={{
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        height: 20,
        minWidth: 20,
        px: 0.75,
        borderRadius: 10,
        border: 1,
        borderColor: "divider",
        color: "warning.main",
        fontSize: "0.75rem",
        fontWeight: 500,
        lineHeight: 1,
        fontVariantNumeric: "tabular-nums",
      }}
    >
      {count}
    </Box>
  );
}

function TabLabel({ label, attention = 0 }: { label: string; attention?: number }) {
  if (attention === 0) return label;
  return (
    <Stack direction="row" spacing={0.75} component="span" sx={{ alignItems: "center" }}>
      <span>{label}</span>
      <AttentionCount count={attention} />
    </Stack>
  );
}

/**
 * A page of cards split into tabs. The open tab lives in the URL (``?tab=``, the first one when absent or unknown),
 * so a link can open a page on one tab and one card (``&card=``). Switching tabs replaces the URL: back leaves the page.
 * Every panel stays mounted, only hidden, so a draft in one tab survives switching to another.
 */
export function TabbedCards({ tabs, label, header }: { tabs: CardTab[]; label: string; header?: ReactNode }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const asked = params.get("tab");
  const current = tabs.some((t) => t.value === asked) ? asked : tabs[0]?.value;
  // Switching tabs drops the card a link pointed to: its outline belonged to that visit.
  const open = (value: string) => router.replace(`${pathname}?tab=${encodeURIComponent(value)}`, { scroll: false });
  return (
    <FocusedCards>
      <Stack spacing={2}>
        {header}
        <Tabs
          value={current}
          onChange={(_event, value: string) => open(value)}
          aria-label={label}
          variant="scrollable"
          scrollButtons="auto"
          sx={{ borderBottom: 1, borderColor: "divider", minHeight: 40, "& .MuiTab-root": { minHeight: 40, textTransform: "none" } }}
        >
          {tabs.map(({ value, label: tabLabel, attention }) => (
            <Tab
              key={value}
              value={value}
              label={<TabLabel label={tabLabel} attention={attention} />}
              id={`tab-${value}`}
              aria-controls={`panel-${value}`}
            />
          ))}
        </Tabs>
        {tabs.map(({ value, cards, notice }) => (
          <Box key={value} role="tabpanel" id={`panel-${value}`} aria-labelledby={`tab-${value}`} hidden={current !== value}>
            <Stack spacing={3}>
              {notice}
              <CardGrid>{cards}</CardGrid>
            </Stack>
          </Box>
        ))}
      </Stack>
    </FocusedCards>
  );
}
