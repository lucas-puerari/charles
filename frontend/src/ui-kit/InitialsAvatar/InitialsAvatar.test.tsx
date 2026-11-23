import { fireEvent, render, screen } from "@testing-library/react";

import { AvatarStack, InitialsAvatar } from "@/ui-kit";

describe("InitialsAvatar", () => {
  it("shows the initials, named for screen readers and on hover", async () => {
    render(<InitialsAvatar name="mario.rossi" />);
    const avatar = screen.getByRole("img", { name: "mario.rossi" });
    expect(avatar).toHaveTextContent("MR");
    fireEvent.mouseOver(avatar);
    expect(await screen.findByRole("tooltip")).toHaveTextContent("mario.rossi");
  });

  it("stacks people up to max, then counts the rest", () => {
    render(<AvatarStack names={["ann", "bob", "cy", "dee"]} />);
    expect(screen.getAllByRole("img")).toHaveLength(2);
    expect(screen.getByText("+2")).toBeInTheDocument();
  });
});
