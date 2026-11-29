"use client";

import { Suspense } from "react";

import { AppearanceSettings } from "@/components/AppearanceSettings";
import { ProfileSettings } from "@/components/ProfileSettings";
import { CardGrid, FocusedCards } from "@/ui-kit";

/** How you like to work: who you are to the agents and how the console looks. What Charles needs is in Integrations. */
export default function PreferencesPage() {
  return (
    <Suspense>
      <FocusedCards>
        <CardGrid>
          <ProfileSettings />
          <AppearanceSettings />
        </CardGrid>
      </FocusedCards>
    </Suspense>
  );
}
