"use client";

import CheckCircle from "@mui/icons-material/CheckCircle";
import ChevronRight from "@mui/icons-material/ChevronRight";
import ErrorOutline from "@mui/icons-material/ErrorOutlineOutlined";
import Card from "@mui/material/Card";
import Divider from "@mui/material/Divider";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemText from "@mui/material/ListItemText";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import NextLink from "next/link";
import { Fragment } from "react";

import { itemUrl, missingOf, type SetupItem } from "@/lib/setup";
import { AttentionCount } from "@/ui-kit";

/** One quiet line: all set, or not everything could be checked. */
function Line({ ok, children }: { ok: boolean; children: string }) {
  return (
    <Stack direction="row" spacing={1} role="status" sx={{ alignItems: "center" }}>
      {ok ? <CheckCircle fontSize="small" color="success" /> : <ErrorOutline fontSize="small" color="disabled" />}
      <Typography variant="body2" sx={{ color: "text.secondary" }}>
        {children}
      </Typography>
    </Stack>
  );
}

/**
 * What still needs setup: a card like the settings below it, one row per item saying what is missing,
 * each opening the page on its card. Nothing until every status has loaded, and never "all set" when a
 * status could not be read.
 */
export function SetupSummary({ items, loaded, failed }: { items: SetupItem[]; loaded: boolean; failed: boolean }) {
  if (!loaded) return null;
  const missing = missingOf(items);
  if (missing.length === 0) {
    return failed ? (
      <Line ok={false}>Could not check everything: some statuses did not load.</Line>
    ) : (
      <Line ok>Everything turned on is set up.</Line>
    );
  }
  return (
    <Card variant="outlined" component="section" aria-label="Needs setup">
      <Stack
        direction="row"
        spacing={1}
        sx={{ alignItems: "center", px: 2, py: 1.5 }}>
        <Typography component="h2" variant="body1" sx={{ fontWeight: 600 }}>
          Needs setup
        </Typography>
        <AttentionCount count={missing.length} />
      </Stack>
      <List disablePadding>
        {missing.map((item) => (
          <Fragment key={item.card}>
            <Divider component="li" />
            <li>
              <ListItemButton component={NextLink} href={itemUrl(item)} sx={{ px: 2, py: 1, gap: 2 }}>
                <ListItemText
                  primary={item.title}
                  secondary={item.problem}
                  slotProps={{
                    primary: { variant: "body2", sx: { fontWeight: 500 } },
                    secondary: { variant: "body2" },
                  }}
                  sx={{ my: 0, display: "flex", flexDirection: { xs: "column", sm: "row" }, columnGap: 2, alignItems: { sm: "baseline" }, "& .MuiListItemText-primary": { minWidth: 160 } }}
                />
                <Stack
                  direction="row"
                  sx={{ alignItems: "center", color: "text.secondary", flexShrink: 0 }}>
                  <Typography variant="body2" sx={{ color: "inherit" }}>
                    Fix
                  </Typography>
                  <ChevronRight fontSize="small" />
                </Stack>
              </ListItemButton>
            </li>
          </Fragment>
        ))}
      </List>
    </Card>
  );
}
