import { render, screen } from "@testing-library/react";

import { BrandIcon } from "@/components/BrandIcon";

describe("BrandIcon", () => {
  it("draws the brand mark of a source under its name", () => {
    render(<BrandIcon kind="gitlab" />);
    expect(screen.getByRole("img", { name: "GitLab" })).toHaveAttribute("src", "/brands/gitlab.svg");
  });

  it("draws the brand the API names for a provider", () => {
    render(
      <>
        <BrandIcon kind="notion" />
        <BrandIcon kind="github" />
      </>,
    );
    expect(screen.getByRole("img", { name: "Notion" })).toHaveAttribute("src", "/brands/notion.svg");
    expect(screen.getByRole("img", { name: "GitHub" })).toHaveAttribute("src", "/brands/github.svg");
  });

  it("serves the agent marks locally", () => {
    render(
      <>
        <BrandIcon kind="claude" />
        <BrandIcon kind="opencode" size={24} />
        <BrandIcon kind="pi" />
        <BrandIcon kind="codex" />
      </>,
    );
    expect(screen.getByRole("img", { name: "Claude" })).toHaveAttribute("src", "/brands/claude.svg");
    expect(screen.getByRole("img", { name: "opencode" })).toHaveAttribute("src", "/brands/opencode.svg");
    expect(screen.getByRole("img", { name: "pi" })).toHaveAttribute("src", "/brands/pi.svg");
    expect(screen.getByRole("img", { name: "Codex" })).toHaveAttribute("src", "/brands/codex.svg");
  });

  it("shows nothing for an unknown brand, or none", () => {
    const { container } = render(
      <>
        <BrandIcon kind="jira" />
        <BrandIcon kind={null} />
      </>,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
