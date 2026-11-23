import { fireEvent, render, screen } from "@testing-library/react";

import { SettingsCard } from "@/ui-kit";

describe("SettingsCard", () => {
  it("lays out cards", () => {
    render(
      <>
        <SettingsCard icon="i" title="Card" status={{ label: "Off", tone: "default" }} footerEnd={<span>end</span>} />
        <SettingsCard icon="i" title="Bare" subtitle="sub" status={{ label: "Active", tone: "success" }} />
      </>,
    );
    expect(screen.getByRole("article", { name: "Card" })).toHaveTextContent("end");
    expect(screen.getByRole("article", { name: "Bare" })).toHaveTextContent("Active");
  });

  it("puts the on/off switch in the header and explains why it is disabled", async () => {
    const onChange = vi.fn();
    render(
      <>
        <SettingsCard icon="i" title="On" toggle={{ checked: false, onChange, label: "Activate On" }} />
        <SettingsCard icon="i" title="Locked" toggle={{ checked: false, onChange, label: "Activate Locked", disabled: true, hint: "Log in first" }} />
      </>,
    );
    fireEvent.click(screen.getByRole("switch", { name: "Activate On" }));
    expect(onChange).toHaveBeenCalledWith(true);
    const locked = screen.getByRole("switch", { name: "Activate Locked" });
    expect(locked).toBeDisabled();
    fireEvent.mouseOver(screen.getByLabelText("Log in first"));
    expect(await screen.findByText("Log in first")).toBeInTheDocument();
  });
});
