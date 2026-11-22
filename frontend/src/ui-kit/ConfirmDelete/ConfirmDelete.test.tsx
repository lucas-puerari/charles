import { fireEvent, screen, waitFor } from "@testing-library/react";

import { ConfirmDelete } from "@/ui-kit";
import { wrap } from "@/test-utils/render";

afterEach(() => vi.restoreAllMocks());

describe("ConfirmDelete", () => {
  it("confirms before deleting, and shows a failure", async () => {
    const onClose = vi.fn();
    const onDelete = vi
      .fn()
      .mockRejectedValueOnce(new Error("Agent not found"))
      .mockResolvedValueOnce(undefined);
    wrap(
      <ConfirmDelete
        title="Delete Nightly?"
        text="Gone."
        onDelete={onDelete}
        invalidate={["agents"]}
        onClose={onClose}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Agent not found")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
  });
});
