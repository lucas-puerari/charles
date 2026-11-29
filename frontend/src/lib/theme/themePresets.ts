import type { PaletteOptions } from "@mui/material/styles";

export const THEME_PRESETS = ["mono", "ocean", "ember", "forest", "lavender", "rose", "dune", "indigo", "glacier", "olive"] as const;
export type ThemePreset = (typeof THEME_PRESETS)[number];

export const THEME_PRESET_LABELS: Record<ThemePreset, string> = {
  mono: "Mono",
  ocean: "Ocean",
  ember: "Ember",
  forest: "Forest",
  lavender: "Lavender",
  rose: "Rose",
  dune: "Dune",
  indigo: "Indigo",
  glacier: "Glacier",
  olive: "Olive",
};
export const DEFAULT_THEME_PRESET: ThemePreset = "mono";
export const THEME_PRESET_ATTRIBUTE = "data-charles-theme";
export const THEME_PRESET_STORAGE_KEY = "charles-theme";

export function isThemePreset(value: string | null): value is ThemePreset {
  return THEME_PRESETS.some((preset) => preset === value);
}

// Only built-in keys are interpolated. The stored value is validated before it reaches the DOM.
export const INIT_THEME_PRESET_SCRIPT = `try {
  var preset = localStorage.getItem(${JSON.stringify(THEME_PRESET_STORAGE_KEY)});
  if (${JSON.stringify(THEME_PRESETS)}.includes(preset)) {
    document.documentElement.setAttribute(${JSON.stringify(THEME_PRESET_ATTRIBUTE)}, preset);
  }
} catch {}`;

const lightStatus = {
  info: { main: "#2a78d6", contrastText: "#ffffff" },
  success: { main: "#11894a" },
  warning: { main: "#a36400" },
  error: { main: "#cf2c2c" },
};

const darkStatus = {
  info: { main: "#3987e5", contrastText: "#ffffff" },
  success: { main: "#45d483" },
  warning: { main: "#f5b84a" },
  error: { main: "#ff5c5c" },
};

export const PRESET_PALETTES = {
  mono: {
    light: {
      ...lightStatus,
      primary: { main: "#0a0a0a", contrastText: "#ffffff" },
      secondary: { main: "#555555", contrastText: "#ffffff" },
      background: { default: "#ffffff", paper: "#ffffff" },
      text: { primary: "#0a0a0a", secondary: "#555555", disabled: "#a3a3a3" },
      divider: "#e6e6e6",
      action: { hover: "rgba(0, 0, 0, 0.035)", selected: "rgba(0, 0, 0, 0.06)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#ededed", contrastText: "#000000" },
      secondary: { main: "#a0a0a0", contrastText: "#000000" },
      background: { default: "#000000", paper: "#0a0a0a" },
      text: { primary: "#ededed", secondary: "#a0a0a0", disabled: "#5c5c5c" },
      divider: "#222222",
      action: { hover: "rgba(255, 255, 255, 0.045)", selected: "rgba(255, 255, 255, 0.07)" },
    },
  },
  ocean: {
    light: {
      ...lightStatus,
      primary: { main: "#086575", contrastText: "#ffffff" },
      secondary: { main: "#405a82", contrastText: "#ffffff" },
      background: { default: "#edf6f8", paper: "#f9fdff" },
      text: { primary: "#132c3a", secondary: "#415d6b", disabled: "#819aa3" },
      divider: "#c6dce2",
      action: { hover: "rgba(8, 101, 117, 0.06)", selected: "rgba(8, 101, 117, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#72dfeb", contrastText: "#09242c" },
      secondary: { main: "#adc8fb", contrastText: "#11253e" },
      background: { default: "#0a1821", paper: "#102630" },
      text: { primary: "#e7f6fa", secondary: "#a5c3cd", disabled: "#60828e" },
      divider: "#284653",
      action: { hover: "rgba(114, 223, 235, 0.08)", selected: "rgba(114, 223, 235, 0.15)" },
    },
  },
  ember: {
    light: {
      ...lightStatus,
      primary: { main: "#923c20", contrastText: "#ffffff" },
      secondary: { main: "#754953", contrastText: "#ffffff" },
      background: { default: "#f8efe4", paper: "#fff9f1" },
      text: { primary: "#36251e", secondary: "#6a5042", disabled: "#a28b7b" },
      divider: "#e4cdb9",
      action: { hover: "rgba(146, 60, 32, 0.06)", selected: "rgba(146, 60, 32, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#ffab85", contrastText: "#3f1a0e" },
      secondary: { main: "#edb4c0", contrastText: "#381d29" },
      background: { default: "#211612", paper: "#2c1e19" },
      text: { primary: "#faf0e6", secondary: "#d5b8a9", disabled: "#957568" },
      divider: "#53392e",
      action: { hover: "rgba(255, 171, 133, 0.09)", selected: "rgba(255, 171, 133, 0.16)" },
    },
  },
  forest: {
    light: {
      ...lightStatus,
      primary: { main: "#256444", contrastText: "#ffffff" },
      secondary: { main: "#58613d", contrastText: "#ffffff" },
      background: { default: "#edf4e9", paper: "#f9fcf6" },
      text: { primary: "#1b2e21", secondary: "#435e4a", disabled: "#839885" },
      divider: "#c9dbca",
      action: { hover: "rgba(37, 100, 68, 0.06)", selected: "rgba(37, 100, 68, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#83d6a0", contrastText: "#112b1c" },
      secondary: { main: "#c1cd96", contrastText: "#232a14" },
      background: { default: "#0f1b14", paper: "#19281e" },
      text: { primary: "#e7f5e9", secondary: "#abc5af", disabled: "#6c8b75" },
      divider: "#324b3a",
      action: { hover: "rgba(131, 214, 160, 0.08)", selected: "rgba(131, 214, 160, 0.15)" },
    },
  },
  lavender: {
    light: {
      ...lightStatus,
      primary: { main: "#694595", contrastText: "#ffffff" },
      secondary: { main: "#646083", contrastText: "#ffffff" },
      background: { default: "#f2edf9", paper: "#fcf9ff" },
      text: { primary: "#2f2341", secondary: "#5e5172", disabled: "#9486a5" },
      divider: "#ded1eb",
      action: { hover: "rgba(105, 69, 149, 0.06)", selected: "rgba(105, 69, 149, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#d7b4ff", contrastText: "#291a3c" },
      secondary: { main: "#bfc2ed", contrastText: "#23263e" },
      background: { default: "#1c1628", paper: "#292036" },
      text: { primary: "#f6eefc", secondary: "#cab9dc", disabled: "#89769f" },
      divider: "#493959",
      action: { hover: "rgba(215, 180, 255, 0.08)", selected: "rgba(215, 180, 255, 0.15)" },
    },
  },
  rose: {
    light: {
      ...lightStatus,
      primary: { main: "#923458", contrastText: "#ffffff" },
      secondary: { main: "#735369", contrastText: "#ffffff" },
      background: { default: "#faedf1", paper: "#fff8fa" },
      text: { primary: "#3e2430", secondary: "#70505e", disabled: "#a88796" },
      divider: "#eccdd9",
      action: { hover: "rgba(146, 52, 88, 0.06)", selected: "rgba(146, 52, 88, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#ffabc9", contrastText: "#3d1628" },
      secondary: { main: "#d9b2cf", contrastText: "#311f30" },
      background: { default: "#23151c", paper: "#331f29" },
      text: { primary: "#fcedf3", secondary: "#dab6c7", disabled: "#977387" },
      divider: "#543544",
      action: { hover: "rgba(255, 171, 201, 0.08)", selected: "rgba(255, 171, 201, 0.15)" },
    },
  },
  dune: {
    light: {
      ...lightStatus,
      primary: { main: "#77550a", contrastText: "#ffffff" },
      secondary: { main: "#625d4c", contrastText: "#ffffff" },
      background: { default: "#f6f1df", paper: "#fffbee" },
      text: { primary: "#342d19", secondary: "#645a3f", disabled: "#978a69" },
      divider: "#e5d8b5",
      action: { hover: "rgba(119, 85, 10, 0.06)", selected: "rgba(119, 85, 10, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#e9c478", contrastText: "#302409" },
      secondary: { main: "#cebf9e", contrastText: "#292519" },
      background: { default: "#201b11", paper: "#2c2619" },
      text: { primary: "#f7f0df", secondary: "#d1c3a4", disabled: "#8d805f" },
      divider: "#4b412c",
      action: { hover: "rgba(233, 196, 120, 0.08)", selected: "rgba(233, 196, 120, 0.15)" },
    },
  },
  indigo: {
    light: {
      ...lightStatus,
      primary: { main: "#39469c", contrastText: "#ffffff" },
      secondary: { main: "#5f5184", contrastText: "#ffffff" },
      background: { default: "#edf0fb", paper: "#f9faff" },
      text: { primary: "#222947", secondary: "#505c7b", disabled: "#838fab" },
      divider: "#d2d8ef",
      action: { hover: "rgba(57, 70, 156, 0.06)", selected: "rgba(57, 70, 156, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#a9b7ff", contrastText: "#182144" },
      secondary: { main: "#ccbbf0", contrastText: "#302641" },
      background: { default: "#14182b", paper: "#202641" },
      text: { primary: "#eef0fd", secondary: "#b9c2e1", disabled: "#7581ab" },
      divider: "#374467",
      action: { hover: "rgba(169, 183, 255, 0.08)", selected: "rgba(169, 183, 255, 0.15)" },
    },
  },
  glacier: {
    light: {
      ...lightStatus,
      primary: { main: "#1a5789", contrastText: "#ffffff" },
      secondary: { main: "#4c6277", contrastText: "#ffffff" },
      background: { default: "#ecf3fb", paper: "#f8fcff" },
      text: { primary: "#1b2c3e", secondary: "#475d72", disabled: "#8197ac" },
      divider: "#cdddeb",
      action: { hover: "rgba(26, 87, 137, 0.06)", selected: "rgba(26, 87, 137, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#91caff", contrastText: "#122b42" },
      secondary: { main: "#b0c6dc", contrastText: "#1e3041" },
      background: { default: "#111c28", paper: "#1a2a3a" },
      text: { primary: "#eaf5ff", secondary: "#b0c5d9", disabled: "#6d879f" },
      divider: "#344c62",
      action: { hover: "rgba(145, 202, 255, 0.08)", selected: "rgba(145, 202, 255, 0.15)" },
    },
  },
  olive: {
    light: {
      ...lightStatus,
      primary: { main: "#535e17", contrastText: "#ffffff" },
      secondary: { main: "#695836", contrastText: "#ffffff" },
      background: { default: "#f1f3e2", paper: "#fafcf0" },
      text: { primary: "#2a301b", secondary: "#565d43", disabled: "#899174" },
      divider: "#d8dec3",
      action: { hover: "rgba(83, 94, 23, 0.06)", selected: "rgba(83, 94, 23, 0.12)" },
    },
    dark: {
      ...darkStatus,
      primary: { main: "#c3d17d", contrastText: "#242b10" },
      secondary: { main: "#d0bd94", contrastText: "#302918" },
      background: { default: "#1a1e12", paper: "#252b1a" },
      text: { primary: "#eff3e1", secondary: "#bcc6a1", disabled: "#7e8a64" },
      divider: "#404a30",
      action: { hover: "rgba(195, 209, 125, 0.08)", selected: "rgba(195, 209, 125, 0.15)" },
    },
  },
} satisfies Record<ThemePreset, Record<"light" | "dark", PaletteOptions>>;
