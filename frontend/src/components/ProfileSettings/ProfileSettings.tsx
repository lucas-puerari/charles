"use client";

import PersonOutline from "@mui/icons-material/PersonOutlineOutlined";
import Alert from "@mui/material/Alert";
import Autocomplete from "@mui/material/Autocomplete";
import TextField from "@mui/material/TextField";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { profileState } from "@/lib/setup";
import { CardSection, SettingsCard, stateStatus } from "@/ui-kit";
import { api, type Profile } from "@/lib/api";

/** The languages offered first; any other name can still be typed. */
const LANGUAGES = [
  "English",
  "Italian",
  "French",
  "German",
  "Spanish",
  "Portuguese",
  "Dutch",
  "Polish",
  "Swedish",
  "Danish",
  "Norwegian",
  "Finnish",
  "Greek",
  "Romanian",
  "Czech",
  "Hungarian",
  "Ukrainian",
  "Russian",
  "Turkish",
  "Arabic",
  "Hebrew",
  "Hindi",
  "Chinese",
  "Japanese",
  "Korean",
];

/** The form, mounted once the saved profile is known: each field saves when you leave it, like every other setting. */
function ProfileForm({ saved }: { saved: Profile }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Profile>(saved);
  const save = useMutation({
    mutationFn: api.setProfile,
    meta: { success: "Profile saved" },
    onSuccess: (data) => {
      queryClient.setQueryData(["profile"], data);
      setDraft(data);
    },
  });
  const nameMissing = draft.name.trim() === "";
  const languageMissing = draft.language.trim() === "";
  /** Send the profile when it changed and both fields are filled: a blank one stays a draft, flagged in place. */
  const commit = (next: Profile) => {
    const clean = { name: next.name.trim(), language: next.language.trim() };
    if (!clean.name || !clean.language) return;
    if (clean.name === saved.name && clean.language === saved.language) return;
    save.mutate(clean);
  };

  return (
    <SettingsCard
      id="profile"
      icon={<PersonOutline />}
      title="You"
      subtitle="how agents address you"
      status={stateStatus(profileState(saved))}
      description="When you answer a proposal, the agent working on it calls you by this name and writes the reply it leaves in Charles in this language."
    >
      <CardSection title="Profile">
        <TextField
          size="small"
          label="Name"
          value={draft.name}
          error={nameMissing}
          helperText={nameMissing ? "Required" : undefined}
          onChange={(e) => setDraft({ ...draft, name: e.target.value })}
          onBlur={() => commit(draft)}
          slotProps={{ htmlInput: { maxLength: 80 } }}
        />
        {/* A list to pick from, still free text: the server takes any language name, and a saved one may not be listed. */}
        <Autocomplete
          freeSolo
          size="small"
          options={LANGUAGES}
          // A listed language already in the box would filter the list down to itself: show them all then.
          filterOptions={(options, { inputValue }) => {
            const typed = inputValue.trim().toLowerCase();
            if (!typed || options.some((o) => o.toLowerCase() === typed)) return options;
            return options.filter((o) => o.toLowerCase().includes(typed));
          }}
          inputValue={draft.language}
          onInputChange={(_, language) => setDraft((d) => ({ ...d, language }))}
          // Picking from the list changes the value without leaving the field: save it then too.
          onChange={(_, language) => typeof language === "string" && commit({ ...draft, language })}
          onBlur={() => commit(draft)}
          renderInput={(params) => (
            <TextField
              {...params}
              label="Reply language"
              error={languageMissing}
              helperText={languageMissing ? "Required" : undefined}
              slotProps={{
                ...params.slotProps,
                htmlInput: { ...params.slotProps.htmlInput, maxLength: 40 }
              }}
            />
          )}
        />
      </CardSection>
    </SettingsCard>
  );
}

/** Settings card: the name agents call you by and the language of their replies (see ``charles.profile``). */
export function ProfileSettings() {
  const profile = useQuery({ queryKey: ["profile"], queryFn: api.profile, refetchInterval: false });
  if (profile.error) return <Alert severity="error">{profile.error.message}</Alert>;
  return profile.data ? <ProfileForm saved={profile.data} /> : null;
}
