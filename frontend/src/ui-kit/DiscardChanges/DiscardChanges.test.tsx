import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { useDiscardChanges } from "@/ui-kit";

function Form({ dirty, onClose }: { dirty: boolean; onClose: () => void }) {
  const { requestClose, confirming, confirmation } = useDiscardChanges(dirty, onClose);
  return (
    <>
      <p>{confirming ? "Confirming" : "Editing"}</p>
      <button onClick={requestClose}>Close form</button>
      {confirmation}
    </>
  );
}

/** Whether leaving the page is held back by a "you have unsaved changes" prompt. */
function leaveBlocked(): boolean {
  const event = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(event);
  return event.defaultPrevented;
}

describe("useDiscardChanges", () => {
  it("closes at once when nothing changed", () => {
    const onClose = vi.fn();
    render(<Form dirty={false} onClose={onClose} />);
    fireEvent.click(screen.getByRole("button", { name: "Close form" }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("asks before discarding changes; keeping them returns to the form", async () => {
    const onClose = vi.fn();
    render(<Form dirty onClose={onClose} />);
    fireEvent.click(screen.getByRole("button", { name: "Close form" }));
    expect(screen.getByText("Confirming")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Discard unsaved changes?" })).toHaveTextContent("Your changes will be lost.");
    fireEvent.click(screen.getByRole("button", { name: "Keep editing" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText("Editing")).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Close form" }));
    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("Escape on the confirmation keeps editing", async () => {
    const onClose = vi.fn();
    render(<Form dirty onClose={onClose} />);
    fireEvent.click(screen.getByRole("button", { name: "Close form" }));
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(screen.getByText("Editing")).toBeInTheDocument();
    expect(onClose).not.toHaveBeenCalled();
  });

  it("warns before leaving the page only while there are unsaved changes", () => {
    const { rerender, unmount } = render(<Form dirty={false} onClose={() => {}} />);
    expect(leaveBlocked()).toBe(false);
    rerender(<Form dirty onClose={() => {}} />);
    expect(leaveBlocked()).toBe(true);
    rerender(<Form dirty={false} onClose={() => {}} />);
    expect(leaveBlocked()).toBe(false);
    rerender(<Form dirty onClose={() => {}} />);
    unmount();
    expect(leaveBlocked()).toBe(false);
  });
});
