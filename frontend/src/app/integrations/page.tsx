"use client";

import Alert from "@mui/material/Alert";
import { useQuery } from "@tanstack/react-query";

import { AgentCliCards } from "@/components/AgentCliCards";
import { ProviderCard } from "@/components/ProviderCard";
import { api } from "@/lib/api";
import { TabbedCards, type CardTab } from "@/ui-kit";

/** The provider categories, in tab order, as the platform keys them. */
const PROVIDER_TABS = [
  { value: "docs", label: "Documentation" },
  { value: "tasks", label: "Tasks" },
  { value: "code_host", label: "Code" },
] as const;

/** What the agents work with: their CLIs, then each provider category. */
export default function IntegrationsPage() {
  const { data, error } = useQuery({ queryKey: ["providers"], queryFn: api.providers });
  const tabs: CardTab[] = [
    { value: "clis", label: "CLIs", cards: <AgentCliCards /> },
    ...PROVIDER_TABS.map(({ value, label }) => ({
      value,
      label,
      notice: error && <Alert severity="error">{error.message}</Alert>,
      cards: data?.find((category) => category.key === value)?.providers.map((p) => <ProviderCard key={p.kind} p={p} />),
    })),
  ];
  return <TabbedCards tabs={tabs} label="Integrations" />;
}
