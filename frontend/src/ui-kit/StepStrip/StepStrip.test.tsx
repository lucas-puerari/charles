import { fireEvent, render, screen } from "@testing-library/react";

import { edgeMask, StepLegend, StepStrip } from "@/ui-kit";

describe("StepStrip", () => {
  it("draws one cell per step, each named on hover", () => {
    render(
      <StepStrip
        label="Steps of Review MR 42"
        summary="3 steps, 1 failed"
        steps={[
          { tone: "ink", label: "Prompt" },
          { tone: "blue", label: "Read" },
          { tone: "alert", label: "Failed: glab api: exit N" },
        ]}
      />,
    );
    const strip = screen.getByRole("img", { name: "Steps of Review MR 42: 3 steps, 1 failed" });
    const cells = Array.from(strip.children);
    expect(cells.map((c) => c.getAttribute("data-tone"))).toEqual(["ink", "blue", "alert"]);
    expect(cells.map((c) => c.getAttribute("title"))).toEqual(["1. Prompt", "2. Read", "3. Failed: glab api: exit N"]);
    expect(getComputedStyle(cells[1]!).backgroundColor).toBe("rgb(42, 120, 214)");
  });
});

describe("StepStrip scrolling", () => {
  const size = (el: HTMLElement, scrollWidth: number, clientWidth: number) => {
    Object.defineProperty(el, "scrollWidth", { configurable: true, value: scrollWidth });
    Object.defineProperty(el, "clientWidth", { configurable: true, value: clientWidth });
  };

  it("fades the sides with more steps beyond them as it scrolls", () => {
    const steps = Array.from({ length: 50 }, () => ({ tone: "blue" as const, label: "Read" }));
    const { unmount } = render(<StepStrip label="Steps" summary="50 steps" steps={steps} />);
    const strip = screen.getByRole("img");
    expect(strip.style.maskImage).toBe("");
    size(strip, 400, 100);
    fireEvent(window, new Event("resize"));
    expect(strip.style.maskImage).toBe(edgeMask(false, true));
    strip.scrollLeft = 150;
    fireEvent.scroll(strip);
    expect(strip.style.maskImage).toBe(edgeMask(true, true));
    strip.scrollLeft = 300;
    fireEvent.scroll(strip);
    expect(strip.style.maskImage).toBe(edgeMask(true, false));
    unmount();
  });

  it("builds the mask for each side", () => {
    expect(edgeMask(false, false)).toBeUndefined();
    expect(edgeMask(true, false)).toBe("linear-gradient(to right, transparent 0, #000 24px, #000 100%)");
    expect(edgeMask(false, true)).toBe("linear-gradient(to right, #000 0, #000 calc(100% - 24px), transparent 100%)");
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
