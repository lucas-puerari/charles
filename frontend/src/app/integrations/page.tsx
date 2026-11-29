"use client";

import Alert from "@mui/material/Alert";
import { useQuery } from "@tanstack/react-query";
import { Suspense } from "react";

import { AgentCliCards } from "@/components/AgentCliCards";
import { EditorSettings } from "@/components/EditorSettings";
import { GitSettings } from "@/components/GitSettings";
import { ProviderCard } from "@/components/ProviderCard";
import { SetupSummary } from "@/components/SetupSummary";
import { TerminalSettings } from "@/components/TerminalSettings";
import { WorkspaceSettings } from "@/components/WorkspaceSettings";
import { api } from "@/lib/api";
import { missingOf, PROVIDER_TAB, useSetupItems } from "@/lib/setup";
import { TabbedCards, type CardTab } from "@/ui-kit";

/** The provider categories, in tab order, as the platform keys them. */
const PROVIDER_TABS = [
  { key: "docs", label: "Documentation" },
  { key: "tasks", label: "Tasks" },
  { key: "code_host", label: "Code" },
] as const;

/**
 * Everything Charles needs installed or connected: this machine first (sessions start nowhere without it),
 * then the agent CLIs, then each provider category. What is missing is listed on top, each a link to its card.
 */
function IntegrationsPage() {
  const { data, error } = useQuery({ queryKey: ["providers"], queryFn: api.providers });
  const { items, loaded, failed } = useSetupItems();
  const missing = missingOf(items);
  const attention = (tab: string) => missing.filter((i) => i.tab === tab).length;
  const tabs: CardTab[] = [
    {
      value: "system",
      label: "System",
      attention: attention("system"),
      cards: (
        <>
          <WorkspaceSettings />
          <TerminalSettings />
          <GitSettings />
          <EditorSettings />
        </>
      ),
    },
    { value: "agents", label: "Agent CLIs", attention: attention("agents"), cards: <AgentCliCards /> },
    ...PROVIDER_TABS.map(({ key, label }) => ({
      value: PROVIDER_TAB[key],
      label,
      attention: attention(PROVIDER_TAB[key]),
      notice: error && <Alert severity="error">{error.message}</Alert>,
      cards: data?.find((category) => category.key === key)?.providers.map((p) => <ProviderCard key={p.kind} p={p} />),
    })),
  ];
  return <TabbedCards tabs={tabs} label="Integrations" header={<SetupSummary items={items} loaded={loaded} failed={failed} />} />;
}

export default function Page() {
  return (
    <Suspense>
      <IntegrationsPage />
    </Suspense>
  );
}
