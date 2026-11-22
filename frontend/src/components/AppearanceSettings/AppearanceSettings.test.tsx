import { ThemeProvider } from "@mui/material/styles";
import { fireEvent, render, screen } from "@testing-library/react";

import { COLOR_SCHEME_ATTRIBUTE, theme } from "@/lib/theme";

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

afterEach(() => vi.unstubAllGlobals());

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
