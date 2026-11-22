import { fireEvent, render, screen } from "@testing-library/react";

import { LinkChip } from "@/ui-kit";

describe("LinkChip", () => {
  it("links to its page under an accessible name, the name doubling as tooltip", () => {
    render(<LinkChip href="/agents?agent=3" label="Open agent Nightly">Nightly</LinkChip>);
    const link = screen.getByRole("link", { name: "Open agent Nightly" });
    expect(link).toHaveAttribute("href", "/agents?agent=3");
    expect(link).toHaveAttribute("title", "Open agent Nightly");
    expect(link).toHaveTextContent("Nightly");
  });

  it("takes its own tooltip when given", () => {
    render(<LinkChip href="/prompts" label="Open prompt" title="Deps, version 3">Deps</LinkChip>);
    expect(screen.getByRole("link", { name: "Open prompt" })).toHaveAttribute("title", "Deps, version 3");
  });

  it("does not open the clickable row it sits in", () => {
    const onRow = vi.fn();
    render(
      // The capture handler only keeps jsdom from navigating; the chip's own handler still runs.
      <div onClick={onRow} onClickCapture={(e) => e.preventDefault()}>
        <LinkChip href="/agents" label="Open agent">Nightly</LinkChip>
      </div>,
    );
    fireEvent.click(screen.getByRole("link", { name: "Open agent" }));
    expect(onRow).not.toHaveBeenCalled();
  });
});
