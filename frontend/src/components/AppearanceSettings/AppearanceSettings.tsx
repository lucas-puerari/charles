"use client";

import DarkModeOutlined from "@mui/icons-material/DarkModeOutlined";
import LightModeOutlined from "@mui/icons-material/LightModeOutlined";
import PaletteOutlined from "@mui/icons-material/PaletteOutlined";
import SettingsBrightnessOutlined from "@mui/icons-material/SettingsBrightnessOutlined";
import { useColorScheme } from "@mui/material/styles";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";

import { CardSection, SettingsCard } from "@/ui-kit";

const MODES = [
  { value: "system", label: "System", icon: SettingsBrightnessOutlined },
  { value: "light", label: "Light", icon: LightModeOutlined },
  { value: "dark", label: "Dark", icon: DarkModeOutlined },
] as const;

type Mode = (typeof MODES)[number]["value"];

/** Light, dark or system color mode. A per-browser preference: MUI keeps it in localStorage. */
export function AppearanceSettings() {
  const { mode, setMode } = useColorScheme();
  // `mode` is undefined until the saved choice is read on mount; the default is the system's.
  const current: Mode = mode ?? "system";
  const label = MODES.find((m) => m.value === current)?.label ?? "System";
  return (
    <SettingsCard
      icon={<PaletteOutlined />}
      title="Theme"
      subtitle="saved in this browser only"
      status={{ label, tone: "default" }}
      description="Use a light or dark theme, or follow your system."
    >
      <CardSection title="Color mode">
        <ToggleButtonGroup
          exclusive
          fullWidth
          size="small"
          value={current}
          aria-label="Color mode"
          // Clicking the selected button would clear the choice; keep it instead.
          onChange={(_event, value: Mode | null) => value && setMode(value)}
        >
          {MODES.map(({ value, label: text, icon: Icon }) => (
            <ToggleButton key={value} value={value} sx={{ gap: 1, textTransform: "none" }}>
              <Icon fontSize="small" />
              {text}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      </CardSection>
    </SettingsCard>
  );
}
