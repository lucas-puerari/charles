import { render, screen } from "@testing-library/react";

import { StepLegend, StepStrip } from "@/ui-kit";

describe("StepStrip", () => {
  it("draws one cell per step, each named on hover", () => {
    render(
      <StepStrip
        label="Steps of Review MR 42"
        summary="3 steps, 1 failed"
        steps={[
          { tone: "outline", label: "Prompt" },
          { tone: "blue", label: "Read" },
          { tone: "alert", label: "Failed: glab api: exit N" },
        ]}
      />,
    );
    const strip = screen.getByRole("img", { name: "Steps of Review MR 42: 3 steps, 1 failed" });
    const cells = Array.from(strip.children);
    expect(cells.map((c) => c.getAttribute("data-tone"))).toEqual(["outline", "blue", "alert"]);
    expect(cells.map((c) => c.getAttribute("title"))).toEqual(["1. Prompt", "2. Read", "3. Failed: glab api: exit N"]);
    expect(getComputedStyle(cells[1]!).backgroundColor).toBe("rgb(42, 120, 214)");
  });
});

describe("StepLegend", () => {
  it("names every tone", () => {
    render(
      <StepLegend
        items={[
          { tone: "aqua", label: "Act" },
          { tone: "yellow", label: "Check" },
        ]}
      />,
    );
    expect(screen.getByRole("list", { name: "Legend" }).textContent).toBe("ActCheck");
  });
});
