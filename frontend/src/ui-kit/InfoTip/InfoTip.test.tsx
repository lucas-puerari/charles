import { fireEvent, render, screen } from "@testing-library/react";

import { InfoTip } from "@/ui-kit";

describe("InfoTip", () => {
  it("is a focusable icon named by its text, shown as a tooltip on hover", async () => {
    render(<InfoTip text="At API list prices" />);
    const icon = screen.getByLabelText("At API list prices");
    expect(icon).toHaveAttribute("tabindex", "0");
    fireEvent.mouseOver(icon);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("At API list prices");
  });
});
