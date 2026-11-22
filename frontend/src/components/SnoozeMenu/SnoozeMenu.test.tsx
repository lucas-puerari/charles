import { fireEvent, render, screen } from "@testing-library/react";

import { SnoozeMenu } from "@/components/SnoozeMenu";

function anchor(): HTMLElement {
  const button = document.createElement("button");
  document.body.appendChild(button);
  return button;
}

const labels = () => screen.getAllByRole("menuitem").map((m) => m.querySelector(".MuiListItemText-primary")?.textContent);

describe("SnoozeMenu", () => {
  // Local time, so the presets do not depend on the machine's timezone. Wednesday 18 Nov 2026.
  const morning = new Date(2026, 10, 18, 10, 0);
  const evening = new Date(2026, 10, 18, 19, 0);

  it("stays closed without an anchor", () => {
    render(<SnoozeMenu anchor={null} onPick={vi.fn()} onClose={vi.fn()} now={morning} />);
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("offers this evening only before 17:00", () => {
    const { rerender } = render(<SnoozeMenu anchor={anchor()} onPick={vi.fn()} onClose={vi.fn()} now={morning} />);
    expect(labels()).toEqual(["1 hour", "3 hours", "This evening", "Tomorrow 9:00", "Monday 9:00"]);
    rerender(<SnoozeMenu anchor={anchor()} onPick={vi.fn()} onClose={vi.fn()} now={evening} />);
    expect(labels()).toEqual(["1 hour", "3 hours", "Tomorrow 9:00", "Monday 9:00"]);
  });

  it("closes and hands back the time of the picked preset", () => {
    const onPick = vi.fn();
    const onClose = vi.fn();
    render(<SnoozeMenu anchor={anchor()} onPick={onPick} onClose={onClose} now={morning} />);
    fireEvent.click(screen.getByRole("menuitem", { name: /Tomorrow 9:00/ }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onPick).toHaveBeenCalledWith(new Date(2026, 10, 19, 9, 0));
    fireEvent.click(screen.getByRole("menuitem", { name: /^1 hour/ }));
    expect(onPick).toHaveBeenLastCalledWith(new Date(2026, 10, 18, 11, 0));
  });

  it("closes on Escape without picking", () => {
    const onPick = vi.fn();
    const onClose = vi.fn();
    render(<SnoozeMenu anchor={anchor()} onPick={onPick} onClose={onClose} now={morning} />);
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(onPick).not.toHaveBeenCalled();
  });
});
