import { render, screen } from "@testing-library/react";

import { ContextGauge, contextTone } from "@/components/ContextGauge";
import { inApp } from "@/test-utils/render";

describe("ContextGauge", () => {
  it("colours the share by how full the context is", () => {
    expect(contextTone(0.3)).toBe("success");
    expect(contextTone(0.7)).toBe("warning");
    expect(contextTone(0.9)).toBe("error");
  });

  it("shows the share of the window as a bar", () => {
    render(inApp(<ContextGauge session={{ context_tokens: 340_000, context_window: 1_000_000 }} />));
    expect(screen.getByText("34% context")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Context used" })).toHaveAttribute("aria-valuenow", "34");
  });

  it("caps the bar at a full context", () => {
    render(inApp(<ContextGauge session={{ context_tokens: 2_000, context_window: 1_000 }} />));
    expect(screen.getByText("100% context")).toBeInTheDocument();
  });

  it("shows the tokens alone when the window is unknown, and nothing before the first request", () => {
    const { container } = render(inApp(<ContextGauge session={{ context_tokens: 0, context_window: 200_000 }} />));
    expect(container).toBeEmptyDOMElement();
    render(inApp(<ContextGauge session={{ context_tokens: 340_000, context_window: null }} />));
    expect(screen.getByText("340K context")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });
});
