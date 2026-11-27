"use client";

import { AppearanceSettings } from "@/components/AppearanceSettings";
import { EditorSettings } from "@/components/EditorSettings";
import { GitSettings } from "@/components/GitSettings";
import { ProfileSettings } from "@/components/ProfileSettings";
import { TerminalSettings } from "@/components/TerminalSettings";
import { WorkspaceSettings } from "@/components/WorkspaceSettings";
import { TabbedCards, type CardTab } from "@/ui-kit";

/** How you work: who you are, how the console looks, and what Charles may use on this machine. */
const TABS: CardTab[] = [
  { value: "profile", label: "Profile", cards: <ProfileSettings /> },
  { value: "appearance", label: "Appearance", cards: <AppearanceSettings /> },
  {
    value: "workspace",
    label: "Workspace",
    cards: (
      <>
        <WorkspaceSettings />
        <TerminalSettings />
        <GitSettings />
        <EditorSettings />
      </>
    ),
  },
];

export default function PreferencesPage() {
  return <TabbedCards tabs={TABS} label="Preferences" />;
}
