import { render, screen } from "@testing-library/react";

import { EmptyState } from "@/ui-kit";

describe("EmptyState", () => {
  it("says why the list is empty and offers the next step", () => {
    render(<EmptyState action={<button>New agent</button>}>No agents yet.</EmptyState>);
    expect(screen.getByText("No agents yet.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New agent" })).toBeInTheDocument();
  });

  it("sits in an outlined card by default and without one when bare", () => {
    const { container, rerender } = render(<EmptyState>Nothing here</EmptyState>);
    expect(container.querySelector(".MuiPaper-outlined")).not.toBeNull();
    rerender(<EmptyState bare>Nothing here</EmptyState>);
    expect(container.querySelector(".MuiPaper-root")).toBeNull();
    expect(screen.getByText("Nothing here")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });
});
