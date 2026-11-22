"use client";

import Autocomplete from "@mui/material/Autocomplete";
import TextField from "@mui/material/TextField";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, type ProviderOut } from "@/lib/api";

import { OptionLabel } from "@/ui-kit";

interface Page {
  id: string;
  title: string;
  url: string;
}

/** Pick the root page of the documentation (searched by title). */
export function NotionDocsSettings({
  provider,
  onSave,
}: {
  provider: ProviderOut;
  onSave: (config: Record<string, unknown>) => void;
}) {
  const config = provider.config as {
    root_page_id?: string;
    root_page_title?: string;
    root_page_url?: string;
  };
  const current: Page | null = config.root_page_id
    ? {
        id: config.root_page_id,
        title: config.root_page_title ?? "",
        url: config.root_page_url ?? "",
      }
    : null;
  const [query, setQuery] = useState("");
  const pages = useQuery({
    queryKey: ["notion", "pages", query],
    queryFn: () => api.notionPages(query),
    staleTime: 60_000,
  });

  return (
    <Autocomplete
      size="small"
      options={pages.data ?? []}
      loading={pages.isLoading}
      value={current}
      filterOptions={(x) => x}
      getOptionLabel={(o) => o.title}
      isOptionEqualToValue={(a, b) => a.id === b.id}
      onInputChange={(_e, value, reason) =>
        reason === "input" && setQuery(value)
      }
      onChange={(_e, page) =>
        onSave({
          root_page_id: page?.id ?? "",
          root_page_title: page?.title ?? "",
          root_page_url: page?.url ?? "",
        })
      }
      renderOption={(props, o) => (
        <li {...props} key={o.id}>
          <OptionLabel title={o.title} id={o.id} />
        </li>
      )}
      renderInput={(params) => (
        <TextField
          {...params}
          label="Documentation root page"
          placeholder="Search pages"
        />
      )}
    />
  );
}
