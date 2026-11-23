import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

import { FactList, SidePanel } from "@/ui-kit";

describe("SidePanel and FactList", () => {
  it("shows header, chips, actions, tabs and toolbar, without previous and next", async () => {
    const onClose = vi.fn();
    const onTab = vi.fn();
    render(
      <SidePanel
        label="Item details"
        closeLabel="Close details"
        onClose={onClose}
        icon={<span>i</span>}
        overline="GitLab · !3"
        title="Fix login"
        chips={<span>New</span>}
        headerActions={<button>Extra</button>}
        actions={<button>Approve</button>}
        tabs={[
          { value: "a", label: "First" },
          { value: "b", label: "Second" },
        ]}
        tab="a"
        onTab={onTab}
        toolbar={<span>tools</span>}
        footer={<span>footer</span>}
        bodyRole="log"
        bodyLabel="Body"
      >
        <FactList facts={[{ label: "Project", value: "grp/app" }, null, false]} />
      </SidePanel>,
    );
    const panel = screen.getByRole("region", { name: "Item details" });
    expect(within(panel).getByRole("heading", { name: "Fix login" })).toBeInTheDocument();
    expect(within(panel).getByText("grp/app")).toBeInTheDocument();
    expect(within(panel).getByRole("log", { name: "Body" })).toBeInTheDocument();
    expect(within(panel).queryByRole("button", { name: "Previous" })).toBeNull();
    expect(within(panel).queryByRole("button", { name: "Next" })).toBeNull();
    fireEvent.click(within(panel).getByRole("tab", { name: "Second" }));
    expect(onTab).toHaveBeenCalledWith("b");
    fireEvent.click(within(panel).getByRole("button", { name: "Close details" }));
    expect(onClose).not.toHaveBeenCalled(); // it slides out first
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce());
  });

  it("lets a caller that keeps the panel hide it on close and show it again", async () => {
    const onClose = vi.fn();
    const onClosing = vi.fn();
    const panel = (open: boolean) => (
      <SidePanel label="Edit form" role="dialog" open={open} onClose={onClose} onClosing={onClosing} title="Edit">
        body
      </SidePanel>
    );
    const { rerender } = render(panel(true));
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onClosing).toHaveBeenCalledOnce();
    // The caller hides it (e.g. to confirm unsaved changes) before it is off screen.
    rerender(panel(false));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Edit form" })).not.toBeInTheDocument());
    // Hidden by the caller rather than closed, so the caller is not told it closed.
    expect(onClose).not.toHaveBeenCalled();
    rerender(panel(true));
    expect(await screen.findByRole("dialog", { name: "Edit form" })).toBeInTheDocument();
  });
});
