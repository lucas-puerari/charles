import { render, screen } from "@testing-library/react";
import { useContext } from "react";

import PreferencesPage from "./page";
import { FocusedCardContext } from "@/ui-kit";

const nav = vi.hoisted(() => ({ search: "" }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(nav.search) }));

/** A card that says whether the URL points to it, as SettingsCard reads it. */
function Probe({ id }: { id: string }) {
  const focused = useContext(FocusedCardContext) === id;
  return <article aria-label={id} aria-current={focused ? "true" : undefined} />;
}
vi.mock("@/components/ProfileSettings", () => ({ ProfileSettings: () => <Probe id="profile" /> }));
vi.mock("@/components/AppearanceSettings", () => ({ AppearanceSettings: () => <Probe id="theme" /> }));

afterEach(() => {
  nav.search = "";
});

it("shows Profile and Theme side by side, with no tabs: what Charles needs lives in Integrations", () => {
  render(<PreferencesPage />);
  expect(screen.queryByRole("tablist")).toBeNull();
  expect(screen.getAllByRole("article").map((a) => a.getAttribute("aria-label"))).toEqual(["profile", "theme"]);
});

it("points out the card a link names", () => {
  nav.search = "card=profile";
  render(<PreferencesPage />);
  expect(screen.getByRole("article", { name: "profile" })).toHaveAttribute("aria-current", "true");
  expect(screen.getByRole("article", { name: "theme" })).not.toHaveAttribute("aria-current");
});
