"use client";

import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { AgentCliCards } from "@/components/AgentCliCards";
import { AppearanceSettings } from "@/components/AppearanceSettings";
import { EditorSettings } from "@/components/EditorSettings";
import { ProfileSettings } from "@/components/ProfileSettings";
import { ProviderCard } from "@/components/ProviderCard";
import { GitSettings } from "@/components/GitSettings";
import { TerminalSettings } from "@/components/TerminalSettings";
import { WorkspaceSettings } from "@/components/WorkspaceSettings";
import { api } from "@/lib/api";

/** The cards of a tab, on the same grid everywhere (the tab already names the section). */
function CardGrid({ children }: { children: ReactNode }) {
  return (
    <Box
      sx={{
        display: "grid",
        gap: 2,
        gridTemplateColumns: {
          xs: "1fr",
          md: "repeat(2, 1fr)",
          xl: "repeat(3, 1fr)",
        },
      }}
    >
      {children}
    </Box>
  );
}

type SettingsTab = "you" | "appearance" | "workspace" | "clis" | "code_host" | "docs" | "tasks";

const TABS: { value: SettingsTab; label: string }[] = [
  { value: "you", label: "User" },
  { value: "appearance", label: "App" },
  { value: "workspace", label: "System" },
  { value: "clis", label: "CLIs" },
  { value: "docs", label: "Documentation" },
  { value: "tasks", label: "Tasks" },
  { value: "code_host", label: "Code" },
];

const PROVIDER_KEYS = new Set<SettingsTab>(["docs", "tasks", "code_host"]);
const PROVIDER_TABS = TABS.filter((t) => PROVIDER_KEYS.has(t.value));

export default function SettingsPage() {
  const [tab, setTab] = useState<SettingsTab>("you");
  const { data, error } = useQuery({
    queryKey: ["providers"],
    queryFn: api.providers,
  });

  return (
    <Stack spacing={2}>
      <Tabs
        value={tab}
        onChange={(_event, value: SettingsTab) => setTab(value)}
        aria-label="Settings sections"
        variant="scrollable"
        scrollButtons="auto"
        sx={{ borderBottom: 1, borderColor: "divider", minHeight: 40, "& .MuiTab-root": { minHeight: 40, textTransform: "none" } }}
      >
        {TABS.map(({ value, label }) => (
          <Tab key={value} value={value} label={label} id={`settings-tab-${value}`} aria-controls={`settings-panel-${value}`} />
        ))}
      </Tabs>
      {/* Keep forms mounted so a draft in You or Workspace survives switching tabs. */}
      <Box role="tabpanel" id="settings-panel-you" aria-labelledby="settings-tab-you" hidden={tab !== "you"}>
        <CardGrid>
          <ProfileSettings />
        </CardGrid>
      </Box>
      <Box role="tabpanel" id="settings-panel-appearance" aria-labelledby="settings-tab-appearance" hidden={tab !== "appearance"}>
        <CardGrid>
          <AppearanceSettings />
        </CardGrid>
      </Box>
      <Box role="tabpanel" id="settings-panel-workspace" aria-labelledby="settings-tab-workspace" hidden={tab !== "workspace"}>
        <CardGrid>
          <WorkspaceSettings />
          <TerminalSettings />
          <GitSettings />
          <EditorSettings />
        </CardGrid>
      </Box>
      <Box role="tabpanel" id="settings-panel-clis" aria-labelledby="settings-tab-clis" hidden={tab !== "clis"}>
        <CardGrid>
          <AgentCliCards />
        </CardGrid>
      </Box>
      {PROVIDER_TABS.map(({ value }) => (
        <Box key={value} role="tabpanel" id={`settings-panel-${value}`} aria-labelledby={`settings-tab-${value}`} hidden={tab !== value}>
          <Stack spacing={3}>
            {error && <Alert severity="error">{error.message}</Alert>}
            <CardGrid>
              {data?.find((category) => category.key === value)?.providers.map((p) => (
                <ProviderCard key={p.kind} p={p} />
              ))}
            </CardGrid>
          </Stack>
        </Box>
      ))}
    </Stack>
  );
}
