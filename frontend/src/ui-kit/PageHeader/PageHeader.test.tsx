import { fireEvent, render, screen } from "@testing-library/react";

import { PageHeader } from "@/ui-kit";

describe("PageHeader", () => {
  it("shows the intro and its actions", () => {
    const onNew = vi.fn();
    render(<PageHeader actions={<button onClick={onNew}>New agent</button>}>Agents run a prompt with a CLI.</PageHeader>);
    expect(screen.getByText("Agents run a prompt with a CLI.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "New agent" }));
    expect(onNew).toHaveBeenCalledTimes(1);
  });

  it("has no action area without actions", () => {
    const { container } = render(<PageHeader>Just the intro.</PageHeader>);
    expect(screen.getByText("Just the intro.")).toBeInTheDocument();
    // Only the intro line: no empty actions row.
    expect(container.firstElementChild?.children).toHaveLength(1);
  });
});
