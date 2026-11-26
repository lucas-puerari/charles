import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";

import { MessageComposer } from "@/ui-kit";

function Controlled(props: Partial<Parameters<typeof MessageComposer>[0]> & { onSend: () => void }) {
  const [value, setValue] = useState("");
  return <MessageComposer label="Message" value={value} onChange={setValue} {...props} />;
}

describe("MessageComposer", () => {
  it("sends what is typed with the button or Cmd/Ctrl+Enter, once there is text", () => {
    const onSend = vi.fn();
    render(<Controlled onSend={onSend} />);
    const box = screen.getByRole("textbox", { name: "Message" });
    expect(box).toHaveAttribute("placeholder", "Message (Cmd/Ctrl+Enter sends)");
    const button = screen.getByRole("button", { name: "Send" });
    expect(button).toBeDisabled();
    fireEvent.keyDown(box, { key: "Enter", metaKey: true });
    expect(onSend).not.toHaveBeenCalled();

    fireEvent.change(box, { target: { value: "  " } });
    expect(button).toBeDisabled();
    fireEvent.change(box, { target: { value: "hi" } });
    fireEvent.click(button);
    fireEvent.keyDown(box, { key: "Enter", metaKey: true });
    fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
    expect(onSend).toHaveBeenCalledTimes(3);
    fireEvent.keyDown(box, { key: "Enter" });
    fireEvent.keyDown(box, { key: "a", metaKey: true });
    expect(onSend).toHaveBeenCalledTimes(3);
  });

  it("sends empty when the caller allows it, with its own label and placeholder", () => {
    const onSend = vi.fn();
    render(<Controlled onSend={onSend} canSend sendLabel="Draft with agent" placeholder="Optional" maxLength={10} autoFocus />);
    const box = screen.getByRole("textbox", { name: "Message" });
    expect(box).toHaveAttribute("placeholder", "Optional (Cmd/Ctrl+Enter sends)");
    expect(box).toHaveAttribute("maxlength", "10");
    expect(box).toHaveFocus();
    fireEvent.click(screen.getByRole("button", { name: "Draft with agent" }));
    expect(onSend).toHaveBeenCalledTimes(1);
  });

  it("does not send twice while sending, nor anything while disabled", () => {
    const onSend = vi.fn();
    const { rerender } = render(<MessageComposer label="Message" value="hi" onChange={() => {}} onSend={onSend} sending />);
    fireEvent.keyDown(screen.getByRole("textbox", { name: "Message" }), { key: "Enter", metaKey: true });
    expect(onSend).not.toHaveBeenCalled();

    rerender(<MessageComposer label="Message" value="hi" onChange={() => {}} onSend={onSend} disabled />);
    expect(screen.getByRole("textbox", { name: "Message" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Send" })).toBeDisabled();
    fireEvent.keyDown(screen.getByRole("textbox", { name: "Message" }), { key: "Enter", ctrlKey: true });
    expect(onSend).not.toHaveBeenCalled();
  });
});
