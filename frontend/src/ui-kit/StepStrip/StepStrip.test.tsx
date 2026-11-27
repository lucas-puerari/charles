import { render, screen } from "@testing-library/react";

import { StepLegend, StepStrip } from "@/ui-kit";

describe("StepStrip", () => {
  it("draws one cell per step, each named on hover", () => {
    render(
      <StepStrip
        label="Steps of Review MR 42"
        summary="3 steps, 1 failed"
        steps={[
          { tone: "marker", label: "Prompt" },
          { tone: "faint", label: "Read" },
          { tone: "alert", label: "Failed: glab api: exit N" },
        ]}
      />,
    );
    const strip = screen.getByRole("img", { name: "Steps of Review MR 42: 3 steps, 1 failed" });
    const cells = Array.from(strip.children);
    expect(cells.map((c) => c.getAttribute("data-tone"))).toEqual(["marker", "faint", "alert"]);
    expect(cells.map((c) => c.getAttribute("title"))).toEqual(["1. Prompt", "2. Read", "3. Failed: glab api: exit N"]);
    // Height tells the kinds apart without color: a read is short, a prompt and a failure full height.
    expect(cells.map((c) => getComputedStyle(c).height)).toEqual(["14px", "5px", "14px"]);
  });
});

describe("StepLegend", () => {
  it("names every tone", () => {
    render(
      <StepLegend
        items={[
          { tone: "mid", label: "Act" },
          { tone: "ink", label: "Check" },
        ]}
      />,
    );
    expect(screen.getByRole("list", { name: "Legend" }).textContent).toBe("ActCheck");
  });
});
