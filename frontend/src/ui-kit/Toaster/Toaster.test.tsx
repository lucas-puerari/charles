import { act, fireEvent, render, screen } from "@testing-library/react";

import { toast } from "@/lib/toast";
import { TOAST_MS, Toaster } from "@/ui-kit";

describe("Toaster", () => {
  afterEach(() => vi.useRealTimers());

  it("shows nothing until a toast is raised, then shows it bottom right", () => {
    const { container } = render(<Toaster />);
    expect(container).toBeEmptyDOMElement();
    act(() => toast.success("Agent saved"));
    expect(screen.getByRole("alert")).toHaveTextContent("Agent saved");
    expect(container.firstElementChild).toHaveClass("MuiSnackbar-anchorOriginBottomRight");
  });

  it("hides by itself after a while, an error later than a success", () => {
    vi.useFakeTimers();
    render(<Toaster />);
    act(() => toast.success("Merged"));
    act(() => {
      vi.advanceTimersByTime(TOAST_MS.success + 500);
    });
    expect(screen.queryByText("Merged")).toBeNull();
    act(() => toast.error(new Error("glab: 405")));
    act(() => {
      vi.advanceTimersByTime(TOAST_MS.success + 500);
    });
    expect(screen.getByText("glab: 405")).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(TOAST_MS.error);
    });
    expect(screen.queryByText("glab: 405")).toBeNull();
  });

  it("closes on its button, not on a click elsewhere", () => {
    render(
      <>
        <button type="button">Elsewhere</button>
        <Toaster />
      </>,
    );
    act(() => toast.error(new Error("Not found")));
    fireEvent.click(screen.getByRole("button", { name: "Elsewhere" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Not found");
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
