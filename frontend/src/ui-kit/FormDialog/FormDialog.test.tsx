import { fireEvent, render, screen } from "@testing-library/react";

import { FormDialog } from "@/ui-kit";

describe("FormDialog", () => {
  it("submits with Enter only when valid", () => {
    const onSubmit = vi.fn();
    const { rerender } = render(
      <FormDialog title="New" onClose={() => {}} onSubmit={onSubmit} canSubmit={false} error={new Error("Boom")}>
        <input aria-label="Name" />
      </FormDialog>,
    );
    expect(screen.getByText("Boom")).toBeInTheDocument();
    fireEvent.submit(screen.getByLabelText("Name"));
    expect(onSubmit).not.toHaveBeenCalled();
    rerender(
      <FormDialog title="New" onClose={() => {}} onSubmit={onSubmit} canSubmit submitLabel="Create">
        <input aria-label="Name" />
      </FormDialog>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Create" }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("asks before discarding changes and returns to the form when kept", async () => {
    const onClose = vi.fn();
    render(
      <FormDialog title="Edit agent" onClose={onClose} onSubmit={() => {}} canSubmit dirty>
        <input aria-label="Name" />
      </FormDialog>,
    );
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("heading", { name: "Discard unsaved changes?" })).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Keep editing" }));
    expect(await screen.findByRole("heading", { name: "Edit agent" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
