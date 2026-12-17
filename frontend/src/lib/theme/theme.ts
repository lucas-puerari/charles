"use client";

import { extendTheme, type CssVarsThemeOptions } from "@mui/material/styles";

import { COLOR_SCHEME_ATTRIBUTE } from "./colorScheme";
import { DEFAULT_THEME_PRESET, PRESET_PALETTES, THEME_PRESET_ATTRIBUTE, THEME_PRESETS, type ThemePreset } from "./themePresets";

// The fonts come from the `geist` package, loaded in the root layout as CSS variables.
export const FONT_SANS = "var(--font-geist-sans), system-ui, -apple-system, 'Segoe UI', sans-serif";
export const FONT_MONO = "var(--font-geist-mono), ui-monospace, SFMono-Regular, Menlo, monospace";

const STATUS_COLORS = ["success", "warning", "error", "info", "secondary"] as const;

/** Small uppercase monospace label: table headers, section labels, counters. */
const label = { fontFamily: FONT_MONO, fontSize: 11, fontWeight: 500, letterSpacing: "0.06em", textTransform: "uppercase" } as const;

const sharedStyles = {
  shape: { borderRadius: 4 },
  typography: {
    fontFamily: FONT_SANS,
    fontSize: 13.5,
    h5: { fontWeight: 600, letterSpacing: "-0.02em" },
    h6: { fontWeight: 600, letterSpacing: "-0.01em" },
    subtitle1: { fontWeight: 600 },
    subtitle2: { fontWeight: 600 },
    button: { textTransform: "none", fontWeight: 500 },
    overline: label,
  },
  components: {
    // In dark mode MUI lightens raised surfaces with a gradient overlay, so panels and dialogs come out
    // a different grey from cards. Every surface uses the paper color instead, set apart by a border.
    MuiPaper: { styleOverrides: { root: { backgroundImage: "none" } } },
    // Every small icon button (row actions, copy, open, close, previous/next) has the same box and icon size.
    MuiIconButton: {
      styleOverrides: {
        sizeSmall: { width: 32, height: 32, padding: 6, "& .MuiSvgIcon-root": { fontSize: 18 } },
      },
    },
    MuiDrawer: {
      styleOverrides: {
        paper: ({ theme }) => ({ backgroundColor: theme.vars.palette.background.paper, borderColor: theme.vars.palette.divider }),
      },
    },
    MuiDialog: {
      styleOverrides: {
        paper: ({ theme }) => ({
          backgroundColor: theme.vars.palette.background.paper,
          border: `1px solid ${theme.vars.palette.divider}`,
          boxShadow: "0 16px 40px rgba(0, 0, 0, 0.28)",
        }),
      },
    },
    MuiPopover: {
      styleOverrides: {
        paper: ({ theme }) => ({ backgroundColor: theme.vars.palette.background.paper, border: `1px solid ${theme.vars.palette.divider}` }),
      },
    },
    MuiMenu: { defaultProps: { elevation: 0 } },
    MuiBackdrop: {
      styleOverrides: { root: { "&:not(.MuiBackdrop-invisible)": { backgroundColor: "rgba(0, 0, 0, 0.55)" } } },
    },
    // Flat buttons: no shadow, no uppercase. Outlined ones take the divider and darken on hover.
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: { borderRadius: 4 },
        outlined: ({ theme }) => ({
          borderColor: theme.vars.palette.divider,
          "&:hover": { borderColor: theme.vars.palette.text.secondary, backgroundColor: theme.vars.palette.action.hover },
        }),
      },
    },
    MuiButtonGroup: { defaultProps: { disableElevation: true } },
    // A chip is a bordered tag in monospace. A colored one keeps its color on the text and a dot,
    // not as a filled background, so state colors stay distinct from the palette's accent.
    MuiChip: {
      styleOverrides: {
        root: ({ theme }) => ({
          borderRadius: 4,
          fontFamily: FONT_MONO,
          fontWeight: 500,
          fontSize: 12,
          variants: [
            {
              props: { variant: "filled", color: "default" },
              style: { backgroundColor: theme.vars.palette.action.selected },
            },
            ...STATUS_COLORS.flatMap((c) => [
              {
                props: { variant: "filled", color: c },
                style: {
                  backgroundColor: "transparent",
                  color: theme.vars.palette[c].main,
                  border: `1px solid ${theme.vars.palette.divider}`,
                },
              },
              { props: { variant: "outlined", color: c }, style: { borderColor: theme.vars.palette.divider } },
            ]),
            {
              props: { variant: "filled", color: "primary" },
              style: { backgroundColor: theme.vars.palette.primary.main, color: theme.vars.palette.primary.contrastText },
            },
          ],
        }),
        sizeSmall: { height: 22 },
        outlined: ({ theme }) => ({ borderColor: theme.vars.palette.divider }),
      },
    },
    MuiBadge: {
      // Round, MUI's own shape: a circle for one digit, a pill for more.
      styleOverrides: { badge: { fontFamily: FONT_MONO, fontWeight: 500, borderRadius: 999, fontSize: 11 } },
    },
    MuiTooltip: {
      styleOverrides: {
        tooltip: ({ theme }) => ({
          backgroundColor: theme.vars.palette.text.primary,
          color: theme.vars.palette.background.default,
          fontSize: 12,
          borderRadius: 4,
        }),
      },
    },
    MuiTabs: {
      styleOverrides: {
        root: ({ theme }) => ({ minHeight: 40, borderBottom: `1px solid ${theme.vars.palette.divider}` }),
        indicator: { height: 2 },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: ({ theme }) => ({
          minHeight: 40,
          textTransform: "none",
          fontWeight: 500,
          color: theme.vars.palette.text.secondary,
          "&.Mui-selected": { color: theme.vars.palette.text.primary },
        }),
      },
    },
    // Header cells are small uppercase monospace labels on a faint band.
    MuiTableCell: {
      styleOverrides: {
        root: ({ theme }) => ({ borderColor: theme.vars.palette.divider }),
        head: ({ theme }) => ({ ...label, color: theme.vars.palette.text.secondary, backgroundColor: theme.vars.palette.action.hover }),
      },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: ({ theme }) => ({
          "& .MuiOutlinedInput-notchedOutline": { borderColor: theme.vars.palette.divider },
          "&:hover:not(.Mui-focused):not(.Mui-error) .MuiOutlinedInput-notchedOutline": { borderColor: theme.vars.palette.text.secondary },
          "&.Mui-focused .MuiOutlinedInput-notchedOutline": { borderWidth: 1 },
        }),
        // MUI pads a multiline field's box, not its textarea: the scrollbar then sits inset. Pad the textarea instead.
        multiline: ({ ownerState }) => ({
          padding: 0,
          "& .MuiOutlinedInput-input": { padding: ownerState.size === "small" ? "8.5px 14px" : "16.5px 14px" },
        }),
      },
    },
    // On is a state, so a switch that is on takes the success green, not the ink. Kept quiet: a green
    // thumb on a faint green track (MUI's default track is twice as strong). Disabled keeps MUI's own fade.
    MuiSwitch: {
      defaultProps: { color: "success" },
      styleOverrides: { switchBase: { "&.Mui-checked:not(.Mui-disabled) + .MuiSwitch-track": { opacity: 0.28 } } },
    },
    MuiAlert: { styleOverrides: { root: { borderRadius: 4 } } },
    MuiListSubheader: { styleOverrides: { root: ({ theme }) => ({ ...label, color: theme.vars.palette.text.secondary }) } },
  },
} satisfies CssVarsThemeOptions;

function makeTheme(preset: ThemePreset) {
  const root = `:root[${THEME_PRESET_ATTRIBUTE}="${preset}"]`;
  const isDefault = preset === DEFAULT_THEME_PRESET;
  const { light, dark } = PRESET_PALETTES[preset];
  return extendTheme({
    // MUI owns the mode (and still handles system changes). Scope alternate palettes more
    // specifically than Mono so all six combinations can ship in the initial stylesheet.
    rootSelector: isDefault ? ":root" : root,
    colorSchemeSelector: isDefault ? COLOR_SCHEME_ATTRIBUTE : `${root}[${COLOR_SCHEME_ATTRIBUTE}="%s"]`,
    colorSchemes: { light: { palette: light }, dark: { palette: dark } },
    ...sharedStyles,
  });
}

export const theme = makeTheme(DEFAULT_THEME_PRESET);
export const presetStyles = THEME_PRESETS.flatMap((preset) =>
  preset === DEFAULT_THEME_PRESET ? [] : makeTheme(preset).generateStyleSheets(),
);
