import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ComponentProps } from "react";

import { FormPanel } from "@/ui-kit";

type Props = Partial<ComponentProps<typeof FormPanel>>;

function renderPanel(props: Props = {}) {
  const onClose = vi.fn();
  const onSubmit = vi.fn();
  const ui = (over: Props = {}) => (
    <FormPanel title="New prompt" onClose={onClose} onSubmit={onSubmit} canSubmit dirty {...props} {...over}>
      <input aria-label="Name" />
    </FormPanel>
  );
  const view = render(ui());
  return { onClose, onSubmit, rerender: (over: Props) => view.rerender(ui(over)) };
}

describe("FormPanel", () => {
  it("shows the title and the fields, and submits with the button or Enter", () => {
    const { onSubmit } = renderPanel({ submitLabel: "Create", overline: "Prompts" });
    const panel = within(screen.getByRole("dialog", { name: "New prompt" }));
    expect(panel.getByRole("heading", { name: "New prompt" })).toBeInTheDocument();
    expect(panel.getByText("Prompts")).toBeInTheDocument();
    fireEvent.click(panel.getByRole("button", { name: "Create" }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    fireEvent.submit(panel.getByLabelText("Name"));
    expect(onSubmit).toHaveBeenCalledTimes(2);
  });

  it("keeps submit off while invalid, unchanged or saving, and ignores Enter then", () => {
    const { onSubmit, rerender } = renderPanel({ canSubmit: false });
    const save = () => screen.getByRole("button", { name: "Save" });
    expect(save()).toBeDisabled();
    fireEvent.submit(screen.getByLabelText("Name"));
    rerender({ canSubmit: true, dirty: false });
    expect(save()).toBeDisabled();
    fireEvent.submit(screen.getByLabelText("Name"));
    rerender({ canSubmit: true, dirty: true, submitting: true });
    expect(save()).toBeDisabled();
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
    fireEvent.keyDown(screen.getByRole("dialog", { name: "New prompt" }), { key: "Escape" });
    expect(screen.getByRole("dialog", { name: "New prompt" })).toBeInTheDocument(); // nothing closes it while it saves
    fireEvent.submit(screen.getByLabelText("Name"));
    expect(onSubmit).not.toHaveBeenCalled();
    // A form prefilled with something to run can be submitted as it is.
    rerender({ canSubmit: true, dirty: false, submitting: false, allowUnchanged: true });
    expect(save()).toBeEnabled();
    fireEvent.click(save());
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("closes without asking when nothing changed", async () => {
    const { onClose } = renderPanel({ dirty: false });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(2));
  });

  it("hides the panel behind the discard question and brings it back when kept", async () => {
    const { onClose } = renderPanel();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(await screen.findByRole("dialog", { name: "Discard unsaved changes?" })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "New prompt" })).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Keep editing" }));
    expect(await screen.findByRole("dialog", { name: "New prompt" })).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(await screen.findByRole("button", { name: "Discard" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
