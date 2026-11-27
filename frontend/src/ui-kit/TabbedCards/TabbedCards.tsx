"use client";

import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import { useState, type ReactNode } from "react";

export interface CardTab {
  /** Unique within the page: it also builds the tab and panel ids. */
  value: string;
  label: string;
  /** The tab's cards, laid out on the shared grid. */
  cards: ReactNode;
  /** Shown above the cards, full width (an error, a hint). */
  notice?: ReactNode;
}

/** The cards of a tab, on the same grid everywhere (the tab already names the section). */
function CardGrid({ children }: { children: ReactNode }) {
  return (
    <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", md: "repeat(2, 1fr)", xl: "repeat(3, 1fr)" } }}>
      {children}
    </Box>
  );
}

/**
 * A page of cards split into tabs, the first one open. Every panel stays mounted, only hidden,
 * so a draft in one tab survives switching to another.
 */
export function TabbedCards({ tabs, label }: { tabs: CardTab[]; label: string }) {
  const [current, setCurrent] = useState(tabs[0]?.value);
  return (
    <Stack spacing={2}>
      <Tabs
        value={current}
        onChange={(_event, value: string) => setCurrent(value)}
        aria-label={label}
        variant="scrollable"
        scrollButtons="auto"
        sx={{ borderBottom: 1, borderColor: "divider", minHeight: 40, "& .MuiTab-root": { minHeight: 40, textTransform: "none" } }}
      >
        {tabs.map(({ value, label: tabLabel }) => (
          <Tab key={value} value={value} label={tabLabel} id={`tab-${value}`} aria-controls={`panel-${value}`} />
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
  );
}
