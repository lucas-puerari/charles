import { fireEvent, render, screen } from "@testing-library/react";

import PreferencesPage from "./page";

vi.mock("@/components/WorkspaceSettings", () => ({ WorkspaceSettings: () => <div>Workspace card</div> }));
vi.mock("@/components/TerminalSettings", () => ({ TerminalSettings: () => <div>Terminal card</div> }));
vi.mock("@/components/GitSettings", () => ({ GitSettings: () => <div>Git card</div> }));
vi.mock("@/components/EditorSettings", () => ({ EditorSettings: () => <div>Editor card</div> }));
vi.mock("@/components/AppearanceSettings", () => ({ AppearanceSettings: () => <div>Appearance card</div> }));
vi.mock("@/components/ProfileSettings", () => ({ ProfileSettings: () => <input aria-label="Profile draft" /> }));

it("shows Profile, Appearance and Workspace, keeping a draft when switching tabs", () => {
  render(<PreferencesPage />);
  expect(screen.getByRole("tablist", { name: "Preferences" })).toBeInTheDocument();
  expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["Profile", "Appearance", "Workspace"]);
  expect(screen.getByRole("tab", { name: "Profile" })).toHaveAttribute("aria-selected", "true");
  fireEvent.change(screen.getByRole("textbox", { name: "Profile draft" }), { target: { value: "Ada" } });
  fireEvent.click(screen.getByRole("tab", { name: "Appearance" }));
  expect(screen.getByText("Appearance card")).toBeVisible();
  fireEvent.click(screen.getByRole("tab", { name: "Workspace" }));
  for (const card of ["Workspace card", "Terminal card", "Git card", "Editor card"]) expect(screen.getByText(card)).toBeVisible();
  expect(screen.queryByRole("textbox", { name: "Profile draft" })).toBeNull();
  fireEvent.click(screen.getByRole("tab", { name: "Profile" }));
  expect(screen.getByRole("textbox", { name: "Profile draft" })).toHaveValue("Ada");
});
