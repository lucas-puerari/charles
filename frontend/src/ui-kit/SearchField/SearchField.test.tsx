import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";

import { SearchField } from "@/ui-kit";

function Controlled({ onChange, initial = "" }: { onChange?: (v: string) => void; initial?: string }) {
  const [value, setValue] = useState(initial);
  return (
    <SearchField
      label="Search agents"
      placeholder="Name or CLI"
      value={value}
      onChange={(v) => {
        onChange?.(v);
        setValue(v);
      }}
    />
  );
}

describe("SearchField", () => {
  it("reports what is typed and offers to clear it once there is text", () => {
    const onChange = vi.fn();
    render(<Controlled onChange={onChange} />);
    const box = screen.getByRole("textbox", { name: "Search agents" });
    expect(box).toHaveAttribute("placeholder", "Name or CLI");
    expect(screen.queryByRole("button", { name: "Clear search" })).toBeNull();
    fireEvent.change(box, { target: { value: "night" } });
    expect(onChange).toHaveBeenLastCalledWith("night");
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect(onChange).toHaveBeenLastCalledWith("");
    expect(box).toHaveValue("");
    expect(screen.queryByRole("button", { name: "Clear search" })).toBeNull();
  });

  it("clears with Escape without closing what it sits in; an empty field lets Escape through", () => {
    const outer = vi.fn();
    const onChange = vi.fn();
    render(
      <div onKeyDown={(e) => { if (e.key === "Escape") outer(); }}>
        <Controlled initial="pi" onChange={onChange} />
      </div>,
    );
    const box = screen.getByRole("textbox", { name: "Search agents" });
    fireEvent.keyDown(box, { key: "Escape" });
    expect(onChange).toHaveBeenCalledWith("");
    expect(box).toHaveValue("");
    expect(outer).not.toHaveBeenCalled();
    fireEvent.keyDown(box, { key: "Escape" });
    expect(outer).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledTimes(1);
    fireEvent.keyDown(box, { key: "a" });
    expect(onChange).toHaveBeenCalledTimes(1);
  });

  it("defaults its name and placeholder to Search", () => {
    render(<SearchField value="" onChange={() => {}} />);
    expect(screen.getByRole("textbox", { name: "Search" })).toHaveAttribute("placeholder", "Search");
  });
});
