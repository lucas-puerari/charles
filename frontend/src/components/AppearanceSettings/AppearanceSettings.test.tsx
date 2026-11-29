import { ThemeProvider } from "@mui/material/styles";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";

import { COLOR_SCHEME_ATTRIBUTE, theme } from "@/lib/theme";
import { PRESET_PALETTES, THEME_PRESET_ATTRIBUTE, THEME_PRESET_LABELS, THEME_PRESET_STORAGE_KEY, THEME_PRESETS } from "@/lib/theme/themePresets";

import { AppearanceSettings } from "./AppearanceSettings";

const renderCard = () =>
  render(
    <ThemeProvider theme={theme}>
      <AppearanceSettings />
    </ThemeProvider>,
  );

beforeEach(() => {
  localStorage.clear();
  document.documentElement.removeAttribute(COLOR_SCHEME_ATTRIBUTE);
  // jsdom has no matchMedia; MUI reads it to follow the system scheme. Report a light system.
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: false,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
  }));
});

afterEach(() => {
  document.documentElement.removeAttribute(THEME_PRESET_ATTRIBUTE);
  vi.unstubAllGlobals();
});

it("shows each palette's light and dark colors and changes palettes independently of the mode", async () => {
  renderCard();
  const select = screen.getByRole("combobox", { name: "Palette" });
  expect(select).toHaveTextContent("Mono");

  fireEvent.click(screen.getByRole("button", { name: "Dark" }));
  fireEvent.mouseDown(select);
  const list = within(screen.getByRole("listbox"));
  expect(list.getAllByRole("option")).toHaveLength(10);
  for (const preset of THEME_PRESETS) {
    const option = list.getByRole("option", { name: THEME_PRESET_LABELS[preset] });
    const { light, dark } = PRESET_PALETTES[preset];
    expect(option.querySelector('[aria-hidden="true"]')).toHaveStyle({
      backgroundImage: `linear-gradient(135deg, ${light.primary.main} 50%, ${dark.primary.main} 50%)`,
    });
  }
  fireEvent.click(list.getByRole("option", { name: "Lavender" }));
  await waitFor(() => expect(select).toHaveTextContent("Lavender"));
  expect(select.querySelector('[aria-hidden="true"]')).toBeInTheDocument();
  expect(document.documentElement).toHaveAttribute(THEME_PRESET_ATTRIBUTE, "lavender");
  expect(document.documentElement).toHaveAttribute(COLOR_SCHEME_ATTRIBUTE, "dark");
  expect(localStorage.getItem(THEME_PRESET_STORAGE_KEY)).toBe("lavender");

  fireEvent.click(screen.getByRole("button", { name: "Light" }));
  expect(select).toHaveTextContent("Lavender");
  expect(document.documentElement).toHaveAttribute(THEME_PRESET_ATTRIBUTE, "lavender");
  expect(document.documentElement).toHaveAttribute(COLOR_SCHEME_ATTRIBUTE, "light");
});

it("renders Mono in the server markup regardless of the browser state", () => {
  document.documentElement.setAttribute(THEME_PRESET_ATTRIBUTE, "ember");
  const html = renderToStaticMarkup(
    <ThemeProvider theme={theme}>
      <AppearanceSettings />
    </ThemeProvider>,
  );
  // The palette shows in its picker, with no status chip: a theme is a choice, never "Ready" or "Off".
  expect(html).toContain("Mono");
  expect(html).not.toContain("MuiChip");
});

it("shows the palette already restored by the startup script", () => {
  document.documentElement.setAttribute(THEME_PRESET_ATTRIBUTE, "ember");
  renderCard();
  expect(screen.getByRole("combobox", { name: "Palette" })).toHaveTextContent("Ember");
  expect(screen.getByRole("button", { name: "System" })).toHaveAttribute("aria-pressed", "true");
});

it("follows the system by default", () => {
  renderCard();
  expect(screen.getByRole("button", { name: "System" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("article", { name: "Theme" })).toHaveTextContent("System");
});

it("switches to dark and light, applies the scheme to the page and remembers it", () => {
  renderCard();
  fireEvent.click(screen.getByRole("button", { name: "Dark" }));
  expect(screen.getByRole("button", { name: "Dark" })).toHaveAttribute("aria-pressed", "true");
  expect(document.documentElement).toHaveAttribute(COLOR_SCHEME_ATTRIBUTE, "dark");
  expect(localStorage.getItem("mui-mode")).toBe("dark");

  fireEvent.click(screen.getByRole("button", { name: "Light" }));
  expect(document.documentElement).toHaveAttribute(COLOR_SCHEME_ATTRIBUTE, "light");
  expect(localStorage.getItem("mui-mode")).toBe("light");
});

it("keeps the current mode when its button is clicked again", () => {
  renderCard();
  fireEvent.click(screen.getByRole("button", { name: "Dark" }));
  fireEvent.click(screen.getByRole("button", { name: "Dark" }));
  expect(screen.getByRole("button", { name: "Dark" })).toHaveAttribute("aria-pressed", "true");
});

it("falls back to the system label when the saved mode is unknown", () => {
  localStorage.setItem("mui-mode", "sepia");
  renderCard();
  expect(screen.getByRole("article", { name: "Theme" })).toHaveTextContent("System");
  for (const name of ["System", "Light", "Dark"])
    expect(screen.getByRole("button", { name })).toHaveAttribute("aria-pressed", "false");
});
