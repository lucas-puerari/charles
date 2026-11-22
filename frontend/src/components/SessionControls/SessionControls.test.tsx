import { fireEvent, render, screen } from "@testing-library/react";

import { EndSessionButton, ReadOnlyChip, ReadOnlyNotice, isReadOnly } from "@/components/SessionControls";
import { wrap } from "@/test-utils/render";

describe("SessionControls", () => {
  it("only a running session outside Charles' terminal is read-only", () => {
    expect(isReadOnly({ activity: "online", controllable: false })).toBe(true);
    expect(isReadOnly({ activity: "online", controllable: true })).toBe(false);
    expect(isReadOnly({ activity: "offline", controllable: false })).toBe(false);
  });

  it("marks it, as a chip or a compact lock", () => {
    const { rerender } = render(<ReadOnlyChip session={{ activity: "online", controllable: false }} />);
    expect(screen.getByLabelText("Read-only")).toHaveTextContent("Read-only");
    rerender(<ReadOnlyChip session={{ activity: "online", controllable: false }} compact />);
    expect(screen.getByLabelText("Read-only")).not.toHaveTextContent("Read-only");
    rerender(<ReadOnlyChip session={{ activity: "online", controllable: true }} />);
    expect(screen.queryByLabelText("Read-only")).not.toBeInTheDocument();
    rerender(<ReadOnlyNotice session={{ activity: "offline", controllable: false, cli: "pi" }} />);
    expect(screen.queryByText(/read-only/)).not.toBeInTheDocument();
  });

  it("ends nothing when the confirmation is cancelled, and offers nothing for a read-only session", () => {
    wrap(<EndSessionButton session={{ id: 1, controllable: true }} />);
    fireEvent.click(screen.getByRole("button", { name: "End session" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    wrap(<EndSessionButton session={{ id: 2, controllable: false }} />);
    expect(screen.getAllByRole("button", { name: "End session" })).toHaveLength(1);
  });
});
