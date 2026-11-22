import { fireEvent, render, screen, within } from "@testing-library/react";

import { ConfirmDialog } from "@/ui-kit";

describe("ConfirmDialog", () => {
  it("confirms, shows errors, and cannot be closed while busy", () => {
    const onConfirm = vi.fn();
    const onClose = vi.fn();
    const { rerender } = render(
      <ConfirmDialog title="Merge?" confirmLabel="Merge all" color="success" error={new Error("conflict")} onConfirm={onConfirm} onClose={onClose}>
        Two updates
      </ConfirmDialog>,
    );
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByText("conflict")).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: "Merge all" }));
    expect(onConfirm).toHaveBeenCalledOnce();
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(onClose).toHaveBeenCalledOnce();

    rerender(
      <ConfirmDialog title="Merge?" confirmLabel="Merge all" busy onConfirm={onConfirm} onClose={onClose}>
        Two updates
      </ConfirmDialog>,
    );
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(onClose).toHaveBeenCalledOnce();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Merge all" })).toBeDisabled();
  });
});
