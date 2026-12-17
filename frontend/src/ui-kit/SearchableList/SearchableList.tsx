"use client";

import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemText from "@mui/material/ListItemText";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useMemo, useState, type ReactNode } from "react";

import { applyQuery } from "@/lib/query";

import { SearchField } from "../SearchField";

/**
 * A sidebar list with a search box: pick one item. ``secondary`` and ``searchText`` describe each item;
 * the selected one stays highlighted, also while a search hides it.
 */
export function SearchableList<T>({
  items,
  itemKey,
  primary,
  secondary,
  searchText,
  selected,
  onSelect,
  label,
  empty,
  header,
  searchPlaceholder = "Search",
}: {
  items: readonly T[];
  itemKey: (item: T) => string | number;
  primary: (item: T) => string;
  secondary?: (item: T) => ReactNode;
  searchText?: (item: T) => string;
  selected: string | number | null;
  onSelect: (item: T) => void;
  label: string;
  empty: ReactNode;
  header?: ReactNode;
  searchPlaceholder?: string;
}) {
  const [search, setSearch] = useState("");
  const shown = useMemo(
    () => applyQuery(items, { search, searchText: searchText ?? primary }),
    [items, search, searchText, primary],
  );

  return (
    <Paper variant="outlined" sx={{ display: "flex", flexDirection: "column", minHeight: 0, height: "100%" }}>
      <Stack spacing={1} sx={{ p: 1.5, borderBottom: 1, borderColor: "divider" }}>
        {header}
        <SearchField value={search} onChange={setSearch} placeholder={searchPlaceholder} label={`Search ${label}`} fullWidth />
      </Stack>
      {items.length === 0 ? (
        <Typography
          variant="body2"
          sx={{ color: "text.secondary", p: 2 }}>
          {empty}
        </Typography>
      ) : shown.length === 0 ? (
        <Typography
          variant="body2"
          sx={{ color: "text.secondary", p: 2 }}>
          Nothing matches.
        </Typography>
      ) : (
        <List dense aria-label={label} disablePadding sx={{ overflow: "auto", flex: 1 }}>
          {shown.map((item) => {
            const key = itemKey(item);
            const active = key === selected;
            return (
              <ListItemButton key={key} selected={active} onClick={() => onSelect(item)}>
                <ListItemText
                  primary={primary(item)}
                  secondary={secondary?.(item)}
                  slotProps={{ primary: { noWrap: true, sx: { fontWeight: active ? 600 : 400 } } }}
                />
              </ListItemButton>
            );
          })}
        </List>
      )}
    </Paper>
  );
}
