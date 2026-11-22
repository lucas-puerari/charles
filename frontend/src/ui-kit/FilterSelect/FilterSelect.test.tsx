import { fireEvent, render, screen } from "@testing-library/react";

import { FilterSelect } from "@/ui-kit";

describe("FilterSelect", () => {
  it("picks a filter value, empty meaning any", () => {
    const onChange = vi.fn();
    render(<FilterSelect label="Source" value="" options={[{ value: "gitlab", label: "GitLab" }]} onChange={onChange} anyLabel="All sources" />);
    expect(screen.getByRole("combobox", { name: "Source" })).toHaveTextContent("All sources");
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "Source" }));
    fireEvent.click(screen.getByRole("option", { name: "GitLab" }));
    expect(onChange).toHaveBeenCalledWith("gitlab");
  });
});
