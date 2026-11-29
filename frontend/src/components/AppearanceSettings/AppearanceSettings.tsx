"use client";

import DarkModeOutlined from "@mui/icons-material/DarkModeOutlined";
import LightModeOutlined from "@mui/icons-material/LightModeOutlined";
import SettingsBrightnessOutlined from "@mui/icons-material/SettingsBrightnessOutlined";
import Box from "@mui/material/Box";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import { useColorScheme } from "@mui/material/styles";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";

import { PRESET_PALETTES, THEME_PRESET_LABELS, THEME_PRESETS, type ThemePreset } from "@/lib/theme/themePresets";
import { setThemePreset, useThemePreset } from "@/lib/theme/useThemePreset";
import { CardSection, SettingsCard } from "@/ui-kit";

const MODES = [
  { value: "system", label: "System", icon: SettingsBrightnessOutlined },
  { value: "light", label: "Light", icon: LightModeOutlined },
  { value: "dark", label: "Dark", icon: DarkModeOutlined },
] as const;

type Mode = (typeof MODES)[number]["value"];

function PaletteSwatch({ preset, size = 16 }: { preset: ThemePreset; size?: number }) {
  const { light, dark } = PRESET_PALETTES[preset];
  return (
    <Box
      component="span"
      aria-hidden="true"
      sx={{ width: size, height: size, flexShrink: 0, borderRadius: "50%", border: 1, borderColor: "divider" }}
      style={{ backgroundImage: `linear-gradient(135deg, ${light.primary.main} 50%, ${dark.primary.main} 50%)` }}
    />
  );
}

/** Independent palette and color mode, both saved in the current browser. */
export function AppearanceSettings() {
  const { mode, setMode } = useColorScheme();
  const preset = useThemePreset();
  // `mode` is undefined until the saved choice is read on mount; the default is the system's.
  const current: Mode = mode ?? "system";
  const label = MODES.find((m) => m.value === current)?.label ?? "System";
  return (
    <SettingsCard
      icon={<PaletteSwatch preset={preset} size={22} />}
      title="Theme"
      subtitle="saved in this browser only"
      status={{ label: `${THEME_PRESET_LABELS[preset]} · ${label}`, tone: "default" }}
      description="Choose a palette, then use its light or dark version or follow your system."
    >
      <CardSection title="Palette">
        <Select<ThemePreset>
          fullWidth
          size="small"
          value={preset}
          inputProps={{ "aria-label": "Palette" }}
          onChange={(event) => setThemePreset(event.target.value)}
        >
          {THEME_PRESETS.map((value) => (
            <MenuItem key={value} value={value}>
              <Box component="span" sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                <PaletteSwatch preset={value} />
                {THEME_PRESET_LABELS[value]}
              </Box>
            </MenuItem>
          ))}
        </Select>
      </CardSection>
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
