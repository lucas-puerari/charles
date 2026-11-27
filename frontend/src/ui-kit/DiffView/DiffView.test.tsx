import { render, screen } from "@testing-library/react";

import { DiffStat, DiffView } from "@/ui-kit";
import { inApp } from "@/test-utils/render";

describe("DiffView", () => {
  it("shows each line with its kind, and an empty line as a blank row", () => {
    render(
      inApp(
        <DiffView
          lines={[
            { kind: "hunk", text: "@@ -1 +1 @@" },
            { kind: "context", text: "" },
            { kind: "del", text: "old" },
            { kind: "add", text: "new" },
          ]}
        />,
      ),
    );
    const rows = screen.getAllByRole("row");
    expect(rows.map((r) => r.dataset.kind)).toEqual(["hunk", "context", "del", "add"]);
    expect(rows[2]).toHaveTextContent("−old");
    expect(rows[3]).toHaveTextContent("+new");
  });

  it("says when there are no line changes", () => {
    render(inApp(<DiffView lines={[]} maxHeight="none" />));
    expect(screen.getByText("No line changes.")).toBeInTheDocument();
  });

  it("names the lines added and removed", () => {
    render(inApp(<DiffStat added={3} removed={1} />));
    expect(screen.getByLabelText("3 added, 1 removed")).toHaveTextContent("+3 −1");
  });
});
