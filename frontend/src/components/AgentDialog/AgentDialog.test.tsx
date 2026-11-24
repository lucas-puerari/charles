import { fireEvent, screen, waitFor } from "@testing-library/react";

import type { PromptOut } from "@/lib/api";

import { AgentDialog } from "@/components/AgentDialog";
import { AGENT, mockAgentsApi } from "@/test-utils/agents";
import { typeIn, wrap } from "@/test-utils/render";

afterEach(() => vi.restoreAllMocks());

const sharedPrompt = (usedBy: string[]): PromptOut => ({
  id: 5,
  use_for: null,
  name: "Deps",
  body: "Check deps",
  used_by: usedBy,
  included_by: [],
  version: 1,
  created_at: "",
  updated_at: "",
});

describe("AgentDialog", () => {
  it("creates an agent with no repository and no schedule", async () => {
    const sent = mockAgentsApi();
    const onClose = vi.fn();
    wrap(<AgentDialog agent={null} onClose={onClose} />);
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    typeIn(/^Name/, "Triage");
    fireEvent.mouseDown(
      await screen.findByRole("combobox", { name: /Prompt/ }),
    );
    fireEvent.click(await screen.findByRole("option", { name: "Deps" }));
    expect(screen.getByLabelText("Prompt preview")).toHaveTextContent(
      "Check deps",
    );
    expect(
      screen.getByRole("link", { name: "Edit in Prompts" }),
    ).toHaveAttribute("href", "/prompts?id=5");
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: /CLI/ }));
    fireEvent.click(await screen.findByRole("option", { name: "pi" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent).toEqual([
      {
        method: "POST",
        url: "/api/agents",
        body: {
          name: "Triage",
          cli: "pi",
          prompt_id: 5,
          model: null,
          effort: null,
          allowed_tools: [],
        },
      },
    ]);
  });

  it("edits the allowed commands: typed, pasted with commas, removed", async () => {
    const sent = mockAgentsApi();
    const onClose = vi.fn();
    wrap(<AgentDialog agent={AGENT} onClose={onClose} />);
    const input = screen.getByRole("combobox", { name: "Allowed commands" });
    expect(screen.getByText(/Runs of this agent use these without asking/)).toBeInTheDocument();
    fireEvent.change(input, { target: { value: "Bash(jq:*), Bash(git:*)" } });
    fireEvent.keyDown(input, { key: "Enter" });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]).toMatchObject({ method: "PUT", body: { allowed_tools: ["Bash(git:*)", "Bash(jq:*)"] } });
  });

  it("edits an agent and shows server errors", async () => {
    const sent = mockAgentsApi({ status: 409 });
    const onClose = vi.fn();
    wrap(<AgentDialog agent={AGENT} onClose={onClose} />);
    expect(
      screen.getByRole("heading", { name: "Edit Nightly" }),
    ).toBeInTheDocument();
    typeIn(/^Name/, "Weekly");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Already exists")).toBeInTheDocument();
    expect(sent[0]).toMatchObject({
      method: "PUT",
      url: "/api/agents/3",
      body: { name: "Weekly", prompt_id: 5 },
    });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" })); // unsaved changes: asks first
    fireEvent.click(await screen.findByRole("button", { name: "Discard" }));
    expect(onClose).toHaveBeenCalled();
  });
  it("picks a model of the CLI, types a custom one, and resets it when the CLI changes", async () => {
    const sent = mockAgentsApi({ status: 200 });
    const onClose = vi.fn();
    wrap(<AgentDialog agent={AGENT} onClose={onClose} />);
    const model = await screen.findByRole("combobox", { name: /Model/ });
    fireEvent.mouseDown(model);
    fireEvent.click(
      await screen.findByRole("option", { name: "Opus (latest)" }),
    );
    expect(model).toHaveValue("opus");
    fireEvent.change(model, { target: { value: "claude-opus-5-5" } });
    fireEvent.blur(model);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]).toMatchObject({
      method: "PUT",
      body: { model: "claude-opus-5-5" },
    });

    fireEvent.mouseDown(screen.getByRole("combobox", { name: /CLI/ }));
    fireEvent.click(await screen.findByRole("option", { name: "pi" }));
    expect(screen.getByRole("combobox", { name: /Model/ })).toHaveValue("");
  });

  it("picks an effort level of the CLI and resets it when the CLI changes", async () => {
    const sent = mockAgentsApi({ status: 200 });
    const onClose = vi.fn();
    wrap(<AgentDialog agent={{ ...AGENT, effort: "low" }} onClose={onClose} />);
    const effort = await screen.findByRole("combobox", { name: /Effort/ });
    expect(effort).toHaveValue("low");
    fireEvent.mouseDown(effort);
    fireEvent.click(await screen.findByRole("option", { name: "max" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]).toMatchObject({ method: "PUT", body: { effort: "max" } });
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /CLI/ }));
    fireEvent.click(await screen.findByRole("option", { name: "pi" }));
    expect(screen.getByRole("combobox", { name: /Effort/ })).toHaveValue("");
  });

  it("accepts a custom effort when the CLI's levels are provider-specific", async () => {
    mockAgentsApi({ status: 200 });
    wrap(
      <AgentDialog agent={{ ...AGENT, cli: "opencode" }} onClose={() => {}} />,
    );
    const effort = await screen.findByRole("combobox", { name: /Effort/ });
    await screen.findByText(/other variants of the provider work too/);
    fireEvent.change(effort, { target: { value: "thinking-64k" } });
    fireEvent.blur(effort);
    expect(effort).toHaveValue("thinking-64k");
  });

  it("asks for a prompt first when there is none", async () => {
    mockAgentsApi({ prompts: [] });
    wrap(<AgentDialog agent={null} onClose={() => {}} />);
    expect(
      await screen.findByText(/Create a prompt first/),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("says how many other agents share the chosen prompt", async () => {
    mockAgentsApi({ prompts: [sharedPrompt(["Nightly", "Weekly"])] });
    const { unmount } = wrap(<AgentDialog agent={AGENT} onClose={() => {}} />);
    expect(await screen.findByText("Shared with 1 more agent")).toBeInTheDocument();
    unmount();
    vi.restoreAllMocks();
    mockAgentsApi({ prompts: [sharedPrompt(["Nightly", "Weekly", "Hourly"])] });
    wrap(<AgentDialog agent={AGENT} onClose={() => {}} />);
    expect(await screen.findByText("Shared with 2 more agents")).toBeInTheDocument();
    expect(screen.queryByText("Preview")).toBeNull();
  });
});
