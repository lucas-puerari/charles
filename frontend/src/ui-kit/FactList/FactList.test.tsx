import { render, screen } from "@testing-library/react";

import { FactList } from "@/ui-kit";

describe("FactList", () => {
  it("pairs each label with its value, in order, skipping empty entries", () => {
    const { container } = render(
      <FactList
        facts={[
          { label: "Project", value: "g/app" },
          false,
          null,
          undefined,
          { label: "Pipeline", value: <a href="https://gl/p/1">Open pipeline</a> },
          { label: "Threads", value: 0 },
        ]}
      />,
    );
    const terms = [...container.querySelectorAll("dt")].map((dt) => dt.textContent);
    const values = [...container.querySelectorAll("dd")].map((dd) => dd.textContent);
    expect(terms).toEqual(["Project", "Pipeline", "Threads"]);
    expect(values).toEqual(["g/app", "Open pipeline", "0"]);
    expect(screen.getByRole("link", { name: "Open pipeline" })).toHaveAttribute("href", "https://gl/p/1");
  });

  it("renders an empty list when every entry is skipped", () => {
    const { container } = render(<FactList facts={[false, null]} />);
    expect(container.querySelector("dl")).toBeEmptyDOMElement();
  });
});
