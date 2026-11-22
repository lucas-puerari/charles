import { render, screen } from "@testing-library/react";

import { MarkdownView } from "@/ui-kit";

describe("MarkdownView", () => {
  it("renders markdown, opens links in a new tab and never runs raw HTML", () => {
    render(<MarkdownView source={"# Title\n\n- [x] done\n\n[site](https://example.com)\n\n<script>alert(1)</script>"} />);
    expect(screen.getByRole("heading", { name: "Title" })).toBeInTheDocument();
    expect(screen.getByRole("checkbox")).toBeChecked();
    expect(screen.getByRole("link", { name: "site" })).toHaveAttribute("target", "_blank");
    expect(document.querySelector("script")).toBeNull();
  });
});
