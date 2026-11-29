"use client";

import CheckCircle from "@mui/icons-material/CheckCircle";
import ErrorOutline from "@mui/icons-material/ErrorOutline";
import Alert from "@mui/material/Alert";
import AlertTitle from "@mui/material/AlertTitle";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";

import { itemUrl, missingOf, type SetupItem } from "@/lib/setup";
import { LinkChip } from "@/ui-kit";

/**
 * What still needs setup, on both setup pages: one chip per item, opening the page on its card.
 * Nothing until every status has loaded, and never "all set" when a status could not be read.
 */
export function SetupSummary({ items, loaded, failed }: { items: SetupItem[]; loaded: boolean; failed: boolean }) {
  if (!loaded) return null;
  const missing = missingOf(items);
  if (missing.length === 0 && failed) {
    return (
      <Stack direction="row" spacing={1} alignItems="center" role="status">
        <ErrorOutline fontSize="small" color="disabled" />
        <Typography variant="body2" color="text.secondary">
          Could not check everything: some statuses did not load.
        </Typography>
      </Stack>
    );
  }
  if (missing.length === 0) {
    return (
      <Stack direction="row" spacing={1} alignItems="center" role="status">
        <CheckCircle fontSize="small" color="success" />
        <Typography variant="body2" color="text.secondary">
          Everything turned on is set up.
        </Typography>
      </Stack>
    );
  }
  return (
    <Alert severity="warning" variant="outlined">
      <AlertTitle>{missing.length === 1 ? "1 thing needs setup" : `${missing.length} things need setup`}</AlertTitle>
      <Stack direction="row" spacing={1} useFlexGap sx={{ flexWrap: "wrap", mt: 0.5 }}>
        {missing.map((item) => (
          <LinkChip key={item.card} href={itemUrl(item)} label={`Set up ${item.title}`}>
            {item.title}
          </LinkChip>
        ))}
      </Stack>
    </Alert>
  );
}
