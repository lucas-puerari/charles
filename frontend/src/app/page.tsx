"use client";

import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import { useQuery } from "@tanstack/react-query";
import NextLink from "next/link";
import { useState } from "react";

import { Section } from "@/ui-kit";
import { SessionStrip } from "@/components/SessionStrip";
import { InboxList } from "@/components/InboxList";
import { ProviderAlerts } from "@/components/ProviderStatus";
import { StartSessionDialog } from "@/components/StartSessionDialog";
import { YourCall } from "@/components/YourCall";
import { api, type ItemOut, type RunIn } from "@/lib/api";
import { runFromItem } from "@/lib/items";
import { setupUrl } from "@/lib/setup";

export default function HomePage() {
  const { data, error } = useQuery({ queryKey: ["inbox"], queryFn: api.inbox });
  const ws = useQuery({ queryKey: ["workspace"], queryFn: api.workspace });
  const providers = useQuery({ queryKey: ["providers"], queryFn: api.providers });
  const prompts = useQuery({ queryKey: ["prompts"], queryFn: api.prompts });
  const proposals = useQuery({ queryKey: ["proposals"], queryFn: api.proposals });
  const [draft, setDraft] = useState<{ run: RunIn; item: ItemOut } | null>(null);
  // "Needs you" opens an item's details in the work list.
  const [focus, setFocus] = useState<{ id: number } | null>(null);
  const startSession = (item: ItemOut) => setDraft({ run: runFromItem(item, ws.data?.repos ?? [], prompts.data ?? []), item });

  const noActiveProvider =
    providers.data !== undefined && !providers.data.some((c) => c.providers.some((p) => p.active));

  return (
    <Stack spacing={3}>
      {error && <Alert severity="error">{error.message}</Alert>}
      <ProviderAlerts />
      {noActiveProvider && (
        <Alert
          severity="info"
          action={
            <Button component={NextLink} href={setupUrl("integrations", "code")} size="small">
              Integrations
            </Button>
          }
        >
          Turn on a provider (GitLab, Notion) to see what needs your attention there.
        </Alert>
      )}

      {data && data.sessions.length > 0 && <SessionStrip sessions={data.sessions} />}

      {data && (
        <YourCall
          proposals={Array.isArray(proposals.data) ? proposals.data : []}
          sessions={data.sessions}
          items={[...data.items, ...data.snoozed]}
          onOpenItem={(item) => setFocus({ id: item.id })}
        />
      )}

      {data && (
        <Section title="Work" count={data.items.length}>
          <InboxList items={data.items} snoozed={data.snoozed} onStartSession={startSession} focus={focus} />
        </Section>
      )}

      <StartSessionDialog key={draft?.item.id ?? 0} initial={draft?.run ?? null} item={draft?.item} onClose={() => setDraft(null)} />
    </Stack>
  );
}
