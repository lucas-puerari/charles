"use client";

import { createTheme } from "@mui/material/styles";

import { COLOR_SCHEME_ATTRIBUTE } from "./colorScheme";

// Mono: black and white, color only for state (success, warning, error, and blue info for unread and running). The ink is the primary color,
// so selection, focus, tabs and primary buttons are black on light and near-white on dark.
// The fonts come from the `geist` package, loaded in the root layout as CSS variables.
export const FONT_SANS = "var(--font-geist-sans), system-ui, -apple-system, 'Segoe UI', sans-serif";
export const FONT_MONO = "var(--font-geist-mono), ui-monospace, SFMono-Regular, Menlo, monospace";

const STATUS_COLORS = ["success", "warning", "error", "info", "secondary"] as const;

/** Small uppercase monospace label: table headers, section labels, counters. */
const label = { fontFamily: FONT_MONO, fontSize: 11, fontWeight: 500, letterSpacing: "0.06em", textTransform: "uppercase" } as const;

export const theme = createTheme({
  // The scheme is an attribute on <html>, so the Appearance setting can force light or dark;
  // "system" (the default) follows the OS. InitColorSchemeScript in the layout sets it before paint.
  cssVariables: { colorSchemeSelector: COLOR_SCHEME_ATTRIBUTE },
  colorSchemes: {
    light: {
      palette: {
        primary: { main: "#0a0a0a", contrastText: "#ffffff" },
        secondary: { main: "#555555", contrastText: "#ffffff" },
        info: { main: "#2a78d6", contrastText: "#ffffff" },
        success: { main: "#11894a" },
        warning: { main: "#a36400" },
        error: { main: "#cf2c2c" },
        background: { default: "#ffffff", paper: "#ffffff" },
        text: { primary: "#0a0a0a", secondary: "#555555", disabled: "#a3a3a3" },
        divider: "#e6e6e6",
        action: { hover: "rgba(0, 0, 0, 0.035)", selected: "rgba(0, 0, 0, 0.06)" },
      },
    },
    dark: {
      palette: {
        primary: { main: "#ededed", contrastText: "#000000" },
        secondary: { main: "#a0a0a0", contrastText: "#000000" },
        info: { main: "#3987e5", contrastText: "#ffffff" },
        success: { main: "#45d483" },
        warning: { main: "#f5b84a" },
        error: { main: "#ff5c5c" },
        background: { default: "#000000", paper: "#0a0a0a" },
        text: { primary: "#ededed", secondary: "#a0a0a0", disabled: "#5c5c5c" },
        divider: "#222222",
        action: { hover: "rgba(255, 255, 255, 0.045)", selected: "rgba(255, 255, 255, 0.07)" },
      },
    },
  },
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
    // not as a filled background: in Mono, color marks state and nothing else.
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
        multiline: { padding: 0 },
        inputMultiline: ({ ownerState }) => ({ padding: ownerState.size === "small" ? "8.5px 14px" : "16.5px 14px" }),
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
});
