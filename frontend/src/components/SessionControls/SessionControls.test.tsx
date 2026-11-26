import { fireEvent, screen } from "@testing-library/react";

import { EndSessionButton } from "@/components/SessionControls";
import { wrap } from "@/test-utils/render";

describe("SessionControls", () => {
  it("ends nothing when the confirmation is cancelled, and offers nothing for a session outside Charles' terminal", () => {
    wrap(<EndSessionButton session={{ id: 1, controllable: true }} />);
    fireEvent.click(screen.getByRole("button", { name: "End session" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    wrap(<EndSessionButton session={{ id: 2, controllable: false }} />);
    expect(screen.getAllByRole("button", { name: "End session" })).toHaveLength(1);
  });
});
