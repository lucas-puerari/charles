import { act, fireEvent, render, screen, waitForElementToBeRemoved } from "@testing-library/react";

import { CopyButton } from "@/ui-kit";

const LABEL = "Copy resume command";

/** Puts ``clipboard`` on the navigator, as a secure context would; undefined leaves none. */
function setClipboard(clipboard: Pick<Clipboard, "writeText"> | undefined) {
  Object.defineProperty(navigator, "clipboard", { value: clipboard, configurable: true });
}

/** Clicks the button and lets the clipboard promise settle. */
async function copy() {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: LABEL }));
    await Promise.resolve();
  });
}

/** The tooltip text shown on hover. */
async function tooltipText(): Promise<string | null> {
  fireEvent.mouseOver(screen.getByRole("button", { name: LABEL }));
  return (await screen.findByRole("tooltip")).textContent;
}

describe("CopyButton", () => {
  afterEach(() => {
    Reflect.deleteProperty(navigator, "clipboard");
  });

  it("copies the text, says Copied, and goes back to its label once the tooltip closes", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    setClipboard({ writeText });
    render(<CopyButton text="claude --resume x" label={LABEL} />);
    expect(await tooltipText()).toBe(LABEL);
    await copy();
    expect(writeText).toHaveBeenCalledWith("claude --resume x");
    expect(screen.getByRole("tooltip")).toHaveTextContent("Copied");
    fireEvent.mouseLeave(screen.getByRole("button", { name: LABEL }));
    await waitForElementToBeRemoved(() => screen.queryByRole("tooltip"));
    expect(await tooltipText()).toBe(LABEL);
  });

  it("stops saying Copied when the browser refuses the next write", async () => {
    const writeText = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("denied"));
    setClipboard({ writeText });
    render(<CopyButton text="x" label={LABEL} />);
    expect(await tooltipText()).toBe(LABEL);
    await copy();
    expect(screen.getByRole("tooltip")).toHaveTextContent("Copied");
    await copy();
    expect(writeText).toHaveBeenCalledTimes(2);
    expect(screen.getByRole("tooltip")).toHaveTextContent(LABEL);
  });

  it("does nothing outside a secure context, where there is no clipboard", async () => {
    setClipboard(undefined);
    render(<CopyButton text="x" label={LABEL} />);
    await copy();
    expect(await tooltipText()).toBe(LABEL);
  });
});
