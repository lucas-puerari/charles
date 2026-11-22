import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";

import { AllowedToolsPicker, SUGGESTED_TOOLS } from "@/components/AllowedToolsPicker";

function Picker({ cli = "claude", initial = [], onChange }: { cli?: string; initial?: string[]; onChange: (tools: string[]) => void }) {
  const [value, setValue] = useState(initial);
  return (
    <AllowedToolsPicker
      cli={cli}
      value={value}
      onChange={(tools) => {
        onChange(tools);
        setValue(tools);
      }}
    />
  );
}

const field = () => screen.getByRole("combobox", { name: "Allowed commands" });

describe("AllowedToolsPicker", () => {
  it("suggests the common rules not chosen yet", async () => {
    render(<Picker initial={["Bash(git:*)"]} onChange={vi.fn()} />);
    fireEvent.mouseDown(field());
    const options = (await screen.findAllByRole("option")).map((o) => o.textContent);
    expect(options).toEqual(SUGGESTED_TOOLS.filter((t) => t !== "Bash(git:*)"));
  });

  it("adds a typed rule, splits pasted lists and drops duplicates and blanks", () => {
    const onChange = vi.fn();
    render(<Picker initial={["Bash(git:*)"]} onChange={onChange} />);
    fireEvent.change(field(), { target: { value: "Bash(jq:*), , Bash(git:*),Bash(ls:*)" } });
    fireEvent.keyDown(field(), { key: "Enter" });
    expect(onChange).toHaveBeenLastCalledWith(["Bash(git:*)", "Bash(jq:*)", "Bash(ls:*)"]);
    expect(screen.getByRole("button", { name: "Bash(ls:*)" })).toBeInTheDocument();
  });

  it("removes a rule with its chip", () => {
    const onChange = vi.fn();
    render(<Picker initial={["Bash(git:*)", "Bash(jq:*)"]} onChange={onChange} />);
    const chip = screen.getByRole("button", { name: "Bash(jq:*)" });
    fireEvent.click(chip.querySelector(".MuiChip-deleteIcon")!);
    expect(onChange).toHaveBeenLastCalledWith(["Bash(git:*)"]);
  });

  it("explains the list only applies to claude", () => {
    const { unmount } = render(<Picker onChange={vi.fn()} />);
    expect(screen.getByText(/Runs of this agent use these without asking/)).toBeInTheDocument();
    expect(field()).toHaveAttribute("placeholder", "Bash(git:*)");
    unmount();
    render(<Picker cli="pi" initial={["Bash(git:*)"]} onChange={vi.fn()} />);
    expect(screen.getByText("pi does not ask for permissions: this list only applies to claude.")).toBeInTheDocument();
    expect(field()).toHaveAttribute("placeholder", "");
  });
});
