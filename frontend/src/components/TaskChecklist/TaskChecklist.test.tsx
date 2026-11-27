import { render, screen, within } from "@testing-library/react";

import { TaskChecklist } from "@/components/TaskChecklist";
import { inApp } from "@/test-utils/render";

describe("TaskChecklist", () => {
  it("counts what is done, names the task in progress and lists every task with its status", () => {
    render(
      inApp(
        <TaskChecklist
          todos={[
            { id: "1", text: "Parse", status: "completed" },
            { id: "2", text: "Render", status: "in_progress" },
            { id: "3", text: "Test", status: "pending" },
            { id: "4", text: "Polish", status: "cancelled" },
          ]}
        />,
      ),
    );
    const group = within(screen.getByRole("group", { name: "Tasks" }));
    expect(group.getByText("Tasks 1 of 4 done")).toBeInTheDocument();
    expect(group.getByText("· Render")).toBeInTheDocument();
    expect(group.getAllByRole("img").map((i) => i.getAttribute("aria-label"))).toEqual(["Done", "In progress", "To do", "Cancelled"]);
  });

  it("names no current task when none is in progress, and shows nothing for an empty list", () => {
    const { container } = render(inApp(<TaskChecklist todos={[]} />));
    expect(container).toBeEmptyDOMElement();
    render(inApp(<TaskChecklist todos={[{ id: "1", text: "Parse", status: "pending" }]} />));
    expect(screen.getByText("Tasks 0 of 1 done")).toBeInTheDocument();
    expect(screen.queryByText(/^·/)).not.toBeInTheDocument();
  });
});
