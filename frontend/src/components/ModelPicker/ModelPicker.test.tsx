import { fireEvent, screen, within } from "@testing-library/react";

import { ModelPicker } from "@/components/ModelPicker";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

const MODELS = [
  { id: "opus", label: "Opus (latest)", provider: "Aliases" },
  { id: "anthropic/claude-haiku-5-5", label: "claude-haiku-5-5", provider: "anthropic" },
  { id: "local-model", label: "Local", provider: null },
];

const field = () => screen.getByRole("combobox", { name: "Model" });

describe("ModelPicker", () => {
  afterEach(() => vi.restoreAllMocks());

  it("lists the models of the CLI grouped by provider and reports the id of the pick", async () => {
    const calls = mockFetch(() => MODELS);
    const onChange = vi.fn();
    wrap(<ModelPicker cli="pi" value={null} onChange={onChange} />);
    expect(field()).toHaveAttribute("placeholder", "Default of pi");
    expect(screen.getByText("Empty: the CLI's default model")).toBeInTheDocument();
    fireEvent.mouseDown(field());
    const list = within(await screen.findByRole("listbox"));
    expect(list.getByText("Aliases")).toBeInTheDocument();
    expect(list.getByText("anthropic")).toBeInTheDocument();
    expect(list.getByText("Other")).toBeInTheDocument();
    fireEvent.click(list.getByRole("option", { name: "claude-haiku-5-5" }));
    expect(onChange).toHaveBeenCalledWith("anthropic/claude-haiku-5-5");
    expect(calls[0]!.url).toBe("/api/runs/models?cli=pi");
  });

  it("finds a model by label, id or provider", async () => {
    mockFetch(() => MODELS);
    wrap(<ModelPicker cli="pi" value={null} onChange={vi.fn()} />);
    fireEvent.mouseDown(field());
    await screen.findByRole("listbox");
    fireEvent.change(field(), { target: { value: "anthropic/claude" } });
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["claude-haiku-5-5"]);
    fireEvent.change(field(), { target: { value: "aliases" } });
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Opus (latest)"]);
  });

  it("shows the id of a listed model and keeps one it does not list", async () => {
    mockFetch(() => MODELS);
    const { unmount } = wrap(<ModelPicker cli="pi" value="opus" onChange={vi.fn()} />);
    expect(await screen.findByDisplayValue("opus")).toBeInTheDocument();
    unmount();
    wrap(<ModelPicker cli="pi" value="gpt-9" onChange={vi.fn()} />);
    expect(field()).toHaveValue("gpt-9");
  });

  it("keeps a typed id that is not listed when leaving the field", async () => {
    mockFetch(() => MODELS);
    const onChange = vi.fn();
    wrap(<ModelPicker cli="pi" value={null} onChange={onChange} />);
    fireEvent.change(field(), { target: { value: " my-model " } });
    fireEvent.blur(field());
    expect(onChange).toHaveBeenLastCalledWith("my-model");
  });

  it("keeps a typed id that is listed when leaving the field without picking it", async () => {
    mockFetch(() => MODELS);
    const onChange = vi.fn();
    wrap(<ModelPicker cli="pi" value="gpt-9" onChange={onChange} />);
    await screen.findByDisplayValue("gpt-9");
    fireEvent.change(field(), { target: { value: "opus" } });
    fireEvent.blur(field());
    expect(onChange).toHaveBeenLastCalledWith("opus");
  });

  it("commits a typed id with Enter", async () => {
    mockFetch(() => MODELS);
    const onChange = vi.fn();
    wrap(<ModelPicker cli="pi" value={null} onChange={onChange} />);
    fireEvent.change(field(), { target: { value: "my-model" } });
    fireEvent.keyDown(field(), { key: "Enter" });
    expect(onChange).toHaveBeenLastCalledWith("my-model");
  });

  it("goes back to the default when the text is erased", async () => {
    mockFetch(() => MODELS);
    const onChange = vi.fn();
    wrap(<ModelPicker cli="pi" value="gpt-9" onChange={onChange} />);
    fireEvent.change(field(), { target: { value: "   " } });
    expect(onChange).toHaveBeenLastCalledWith(null);
    onChange.mockClear();
    fireEvent.blur(field());
    expect(onChange).not.toHaveBeenCalled();
  });

  it("goes back to the default when the field is cleared", async () => {
    mockFetch(() => MODELS);
    const onChange = vi.fn();
    wrap(<ModelPicker cli="pi" value="opus" onChange={onChange} />);
    await screen.findByDisplayValue("opus");
    fireEvent.click(screen.getByTitle("Clear"));
    expect(onChange).toHaveBeenCalledWith(null);
  });

  it("commits blank text with Enter as the default, not as spaces", async () => {
    mockFetch(() => MODELS);
    const onChange = vi.fn();
    wrap(<ModelPicker cli="pi" value={null} onChange={onChange} />);
    fireEvent.change(field(), { target: { value: "   " } });
    onChange.mockClear();
    fireEvent.keyDown(field(), { key: "Enter" });
    expect(onChange).toHaveBeenCalledWith(null);
    expect(onChange).not.toHaveBeenCalledWith("   ");
  });

  it("asks to type the id when the CLI cannot list its models, even with the hint hidden", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "pi not installed" }), { status: 500 }));
    wrap(<ModelPicker cli="pi" value={null} onChange={vi.fn()} helperText={null} />);
    expect(await screen.findByText("Could not list the models of pi: type the id")).toBeInTheDocument();
  });

  it("does not list models before a CLI is chosen", () => {
    const calls = mockFetch(() => MODELS);
    wrap(<ModelPicker cli="" value={null} onChange={vi.fn()} helperText={null} />);
    expect(calls).toEqual([]);
    expect(screen.queryByText("Empty: the CLI's default model")).toBeNull();
  });
});
