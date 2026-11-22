import { fireEvent, screen } from "@testing-library/react";

import { EffortPicker } from "@/components/EffortPicker";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const EFFORTS = [
  { cli: "claude", levels: ["low", "high", "max"], custom: false },
  { cli: "opencode", levels: ["high"], custom: true },
];

const field = () => screen.getByRole("combobox", { name: "Effort" });

describe("EffortPicker", () => {
  afterEach(() => vi.restoreAllMocks());

  it("offers the levels of the CLI and reports the pick", async () => {
    const calls = mockFetch(() => EFFORTS);
    const onChange = vi.fn();
    wrap(<EffortPicker cli="claude" value={null} onChange={onChange} />);
    expect(screen.getByText("How hard the model thinks; empty: the CLI's default")).toBeInTheDocument();
    expect(field()).toHaveAttribute("placeholder", "Default");
    fireEvent.mouseDown(field());
    expect((await screen.findAllByRole("option")).map((o) => o.textContent)).toEqual(["low", "high", "max"]);
    fireEvent.click(screen.getByRole("option", { name: "high" }));
    expect(onChange).toHaveBeenCalledWith("high");
    expect(calls.map((c) => c.url)).toEqual(["/api/runs/efforts"]);
  });

  it("clears back to the CLI's default", async () => {
    mockFetch(() => EFFORTS);
    const onChange = vi.fn();
    wrap(<EffortPicker cli="claude" value="max" onChange={onChange} />);
    expect(field()).toHaveValue("max");
    fireEvent.click(screen.getByTitle("Clear"));
    expect(onChange).toHaveBeenCalledWith(null);
  });

  it("takes any variant when the CLI's levels depend on the provider, on leaving the field", async () => {
    mockFetch(() => EFFORTS);
    const onChange = vi.fn();
    wrap(<EffortPicker cli="opencode" value="high" onChange={onChange} />);
    expect(await screen.findByText("How hard the model thinks; empty: the CLI's default; other variants of the provider work too")).toBeInTheDocument();
    fireEvent.change(field(), { target: { value: " minimal " } });
    fireEvent.blur(field());
    expect(onChange).toHaveBeenLastCalledWith("minimal");
    onChange.mockClear();
    // Emptied: back to the default.
    fireEvent.change(field(), { target: { value: "" } });
    fireEvent.blur(field());
    expect(onChange).toHaveBeenLastCalledWith(null);
  });

  it("does not report leaving a free-text field unchanged", async () => {
    mockFetch(() => EFFORTS);
    const onChange = vi.fn();
    wrap(<EffortPicker cli="opencode" value="high" onChange={onChange} />);
    await screen.findByText(/other variants of the provider work too/);
    fireEvent.blur(field());
    expect(onChange).not.toHaveBeenCalled();
  });

  it("ignores typed words for a CLI with a fixed list", async () => {
    mockFetch(() => EFFORTS);
    const onChange = vi.fn();
    wrap(<EffortPicker cli="claude" value={null} onChange={onChange} />);
    await screen.findByText(/How hard the model thinks/);
    fireEvent.change(field(), { target: { value: "turbo" } });
    fireEvent.blur(field());
    expect(onChange).not.toHaveBeenCalled();
  });

  it("hides the hint on request but always explains free-text levels", async () => {
    mockFetch(() => EFFORTS);
    const { unmount } = wrap(<EffortPicker cli="claude" value={null} onChange={vi.fn()} helperText={null} />);
    expect(screen.queryByText(/How hard the model thinks/)).toBeNull();
    unmount();
    wrap(<EffortPicker cli="opencode" value={null} onChange={vi.fn()} helperText={null} />);
    expect(await screen.findByText("other variants of the provider work too")).toBeInTheDocument();
  });

  it("has nothing to offer for a CLI without levels", async () => {
    mockFetch(() => EFFORTS);
    wrap(<EffortPicker cli="pi" value={null} onChange={vi.fn()} />);
    fireEvent.mouseDown(field());
    expect(await screen.findByText("No options")).toBeInTheDocument();
  });
});
