import { render, screen } from "@testing-library/react";

import { OptionLabel } from "@/ui-kit";

describe("OptionLabel", () => {
  it("shows the title and the first 8 characters of the id without dashes", () => {
    render(<OptionLabel title="Untitled" id="1a2b-3c4d-5e6f-7a8b" />);
    expect(screen.getByText("Untitled")).toBeInTheDocument();
    expect(screen.getByText("1a2b3c4d")).toBeInTheDocument();
  });

  it("tells same-named objects apart", () => {
    render(
      <>
        <OptionLabel title="Untitled" id="aaaaaaaa-0000" />
        <OptionLabel title="Untitled" id="bbbbbbbb-0000" />
      </>,
    );
    expect(screen.getAllByText("Untitled")).toHaveLength(2);
    expect(screen.getByText("aaaaaaaa")).toBeInTheDocument();
    expect(screen.getByText("bbbbbbbb")).toBeInTheDocument();
  });

  it("keeps a short id whole", () => {
    render(<OptionLabel title="Tasks" id="ds1" />);
    expect(screen.getByText("ds1")).toBeInTheDocument();
  });
});
