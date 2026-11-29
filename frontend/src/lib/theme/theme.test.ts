import type { Theme } from "@mui/material/styles";

import { COLOR_SCHEME_ATTRIBUTE, FONT_MONO, presetStyles, theme } from "@/lib/theme";
import { DEFAULT_THEME_PRESET, PRESET_PALETTES, THEME_PRESET_ATTRIBUTE, THEME_PRESETS } from "@/lib/theme/themePresets";

type PaperStyle = (props: { theme: Theme }) => Record<string, unknown>;
interface Scheme { palette: { primary: { main: string }; background: { paper: string } } }
/** The CSS-variables side of the theme, which the base ``Theme`` type leaves optional. */
const css = theme as unknown as {
  colorSchemes: Record<"light" | "dark", Scheme>;
  vars: {
    palette: {
      background: { paper: string; default: string };
      divider: string;
      warning: { main: string };
      primary: { main: string; contrastText: string };
      text: { primary: string; secondary: string };
      action: { hover: string; selected: string };
    };
  };
};

/** A style override given as a function of the theme, called with the theme. */
type Styled = "MuiButton" | "MuiChip" | "MuiTabs" | "MuiTab" | "MuiTableCell" | "MuiOutlinedInput" | "MuiTooltip" | "MuiListSubheader";
const styleOf = (name: Styled, slot: string): Record<string, unknown> => {
  const overrides = theme.components?.[name]?.styleOverrides as Record<string, (p: { theme: Theme }) => Record<string, unknown>>;
  return overrides[slot]!({ theme });
};

/** The ``paper`` style override of a component, called with the theme. */
const paperOf = (name: "MuiDrawer" | "MuiDialog" | "MuiPopover") =>
  (theme.components?.[name]?.styleOverrides as { paper: PaperStyle }).paper({ theme });

describe("theme", () => {
  it("follows the system color scheme with the mono palette", () => {
    // The ink is the primary color: black on light, near-white on dark.
    expect(css.colorSchemes.light.palette.primary.main).toBe("#0a0a0a");
    expect(css.colorSchemes.dark.palette.primary.main).toBe("#ededed");
    expect(css.colorSchemes.light.palette.background.paper).toBe("#ffffff");
    expect(css.colorSchemes.dark.palette.background.paper).toBe("#0a0a0a");
    expect(theme.shape.borderRadius).toBe(4);
    expect(theme.typography.fontFamily).toMatch(/^var\(--font-geist-sans\), system-ui/);
  });

  const alternates = THEME_PRESETS.filter((preset) => preset !== DEFAULT_THEME_PRESET);
  it.each(alternates)("ships both %s palette variants with scoped CSS variables", (preset) => {
    const root = `:root[${THEME_PRESET_ATTRIBUTE}="${preset}"]`;
    for (const mode of ["light", "dark"] as const) {
      const modeSelector = `${root}[${COLOR_SCHEME_ATTRIBUTE}="${mode}"]`;
      const selector = mode === "light" ? `${root}, ${modeSelector}` : modeSelector;
      const { primary, background, text } = PRESET_PALETTES[preset][mode];
      const sheet = presetStyles.find((entry) => selector in entry);
      expect(sheet?.[selector]).toMatchObject({
        colorScheme: mode,
        "--mui-palette-primary-main": primary.main,
        "--mui-palette-background-default": background.default,
        "--mui-palette-background-paper": background.paper,
        "--mui-palette-text-primary": text.primary,
      });
    }
  });

  it("keeps state colors off chip backgrounds", () => {
    const root = theme.components?.MuiChip?.styleOverrides?.root as (p: { theme: Theme }) => {
      variants: { props: { variant: string; color: string }; style: { backgroundColor?: string; color?: string } }[];
    };
    const warning = root({ theme }).variants.find((v) => v.props.variant === "filled" && v.props.color === "warning");
    expect(warning?.style).toMatchObject({ backgroundColor: "transparent", color: css.vars.palette.warning.main });
  });

  it("paints every raised surface with the paper color of the current scheme", () => {
    const paper = css.vars.palette.background.paper;
    const divider = css.vars.palette.divider;
    expect(paper).toMatch(/^var\(--/);
    expect(paperOf("MuiDrawer")).toEqual({ backgroundColor: paper, borderColor: divider });
    expect(paperOf("MuiDialog")).toMatchObject({ backgroundColor: paper, border: `1px solid ${divider}` });
    expect(paperOf("MuiPopover")).toEqual({ backgroundColor: paper, border: `1px solid ${divider}` });
    // No dark-mode gradient that would set panels apart from cards.
    expect(theme.components?.MuiPaper?.styleOverrides?.root).toEqual({ backgroundImage: "none" });
  });

  it("gives small icon buttons one size", () => {
    expect(theme.components?.MuiIconButton?.styleOverrides?.sizeSmall).toMatchObject({ width: 32, height: 32 });
  });

  it("draws borders and secondary text from the scheme variables", () => {
    const { divider, text, action, background, primary } = css.vars.palette;
    expect(divider).toMatch(/^var\(--/);
    expect(styleOf("MuiButton", "outlined")).toEqual({
      borderColor: divider,
      "&:hover": { borderColor: text.secondary, backgroundColor: action.hover },
    });
    expect(styleOf("MuiChip", "outlined")).toEqual({ borderColor: divider });
    expect(styleOf("MuiTabs", "root")).toEqual({ minHeight: 40, borderBottom: `1px solid ${divider}` });
    expect(styleOf("MuiTab", "root")).toMatchObject({ color: text.secondary, "&.Mui-selected": { color: text.primary } });
    expect(styleOf("MuiTableCell", "root")).toEqual({ borderColor: divider });
    expect(styleOf("MuiOutlinedInput", "root")).toMatchObject({
      "& .MuiOutlinedInput-notchedOutline": { borderColor: divider },
      "&:hover:not(.Mui-focused):not(.Mui-error) .MuiOutlinedInput-notchedOutline": { borderColor: text.secondary },
    });
    // The tooltip inverts the page: ink background, page-colored text.
    expect(styleOf("MuiTooltip", "tooltip")).toMatchObject({ backgroundColor: text.primary, color: background.default });
    // A primary chip is the one filled with ink.
    const chip = styleOf("MuiChip", "root") as { variants: { props: { variant: string; color: string }; style: unknown }[] };
    expect(chip.variants.find((v) => v.props.variant === "filled" && v.props.color === "primary")?.style).toEqual({
      backgroundColor: primary.main,
      color: primary.contrastText,
    });
  });

  it("pads a multiline field's textarea, so its scrollbar sits against the border", () => {
    const overrides = theme.components?.MuiOutlinedInput?.styleOverrides as {
      multiline: Record<string, unknown>;
      inputMultiline: (p: { ownerState: { size?: string } }) => Record<string, unknown>;
    };
    expect(overrides.multiline).toEqual({ padding: 0 });
    expect(overrides.inputMultiline({ ownerState: {} })).toEqual({ padding: "16.5px 14px" });
    expect(overrides.inputMultiline({ ownerState: { size: "small" } })).toEqual({ padding: "8.5px 14px" });
  });

  it("sets table headers and list subheaders as small monospace labels", () => {
    const { text, action } = css.vars.palette;
    const label = { fontFamily: FONT_MONO, fontSize: 11, textTransform: "uppercase" };
    expect(styleOf("MuiTableCell", "head")).toMatchObject({ ...label, color: text.secondary, backgroundColor: action.hover });
    expect(styleOf("MuiListSubheader", "root")).toMatchObject({ ...label, color: text.secondary });
  });

  it("colors a switch that is on with the success green, on a faint track", () => {
    expect(theme.components?.MuiSwitch?.defaultProps).toEqual({ color: "success" });
    expect(theme.components?.MuiSwitch?.styleOverrides?.switchBase).toEqual({
      "&.Mui-checked:not(.Mui-disabled) + .MuiSwitch-track": { opacity: 0.28 },
    });
  });
});
