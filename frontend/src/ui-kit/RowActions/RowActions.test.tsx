import { fireEvent, render, screen } from "@testing-library/react";

import { RowActions } from "@/ui-kit";

describe("RowActions", () => {
  it("names both buttons after the row and calls back", () => {
    const onEdit = vi.fn();
    const onDelete = vi.fn();
    render(<RowActions what="agent Nightly" onEdit={onEdit} onDelete={onDelete} />);
    fireEvent.click(screen.getByRole("button", { name: "Edit agent Nightly" }));
    expect(onEdit).toHaveBeenCalledTimes(1);
    expect(onDelete).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Delete agent Nightly" }));
    expect(onDelete).toHaveBeenCalledTimes(1);
  });

  it("keeps delete visible but off, saying why", async () => {
    const onDelete = vi.fn();
    render(<RowActions what="prompt Deps" onEdit={() => {}} onDelete={onDelete} deleteBlocked="Used by Nightly" />);
    const del = screen.getByRole("button", { name: "Delete prompt Deps" });
    expect(del).toBeDisabled();
    fireEvent.click(del);
    expect(onDelete).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Edit prompt Deps" })).toBeEnabled();
    fireEvent.mouseOver(del.parentElement!);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("Used by Nightly");
  });
});
