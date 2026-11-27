import { todosOf } from "@/lib/todos";
import type { ConversationEntry } from "@/lib/api";

type E = Pick<ConversationEntry, "kind" | "tool" | "text">;
const call = (tool: string, input: unknown): E => ({ kind: "tool_call", tool, text: typeof input === "string" ? input : JSON.stringify(input) });
const result = (tool: string | null, text: string): E => ({ kind: "tool_result", tool, text });

describe("todos", () => {
  it("is null when the agent never kept a task list", () => {
    expect(todosOf([{ kind: "user", tool: null, text: "hi" }, call("Bash", { command: "ls" })])).toBeNull();
  });

  it("takes the last whole list, skipping items without text and reading unknown statuses as to do", () => {
    const todos = todosOf([
      call("todowrite", { todos: [{ content: "Old", status: "pending" }] }),
      call("TodoWrite", { todos: [{ content: "Plan", status: "completed" }, { content: "Build", status: "weird" }, null, { status: "pending" }, { subject: "Ship", status: "cancelled" }] }),
      call("todowrite", "{broken"),
      call("todowrite", { todos: "not a list" }),
    ]);
    expect(todos).toEqual([
      { id: "0", text: "Plan", status: "completed" },
      { id: "1", text: "Build", status: "pending" },
      { id: "4", text: "Ship", status: "cancelled" },
    ]);
  });

  it("takes codex's plan, a whole list each time", () => {
    const todos = todosOf([
      call("update_plan", { plan: [{ step: "Old", status: "completed" }] }),
      call("update_plan", { explanation: "x", plan: [{ step: "Read", status: "completed" }, { step: "Fix", status: "in_progress" }] }),
      call("update_plan", { plan: "not a list" }),
    ]);
    expect(todos).toEqual([
      { id: "0", text: "Read", status: "completed" },
      { id: "1", text: "Fix", status: "in_progress" },
    ]);
  });

  it("follows Claude's TaskCreate answers and TaskUpdate calls", () => {
    const todos = todosOf([
      call("TaskUpdate", { taskId: "1", status: "completed" }),
      call("TaskCreate", { subject: "A" }),
      result("TaskCreate", "Task #1 created successfully: Write the parser"),
      result("TaskCreate", "Task could not be created"),
      result("Bash", "Task #9 created successfully: not a task"),
      result("TaskCreate", "Task #2 created successfully: Render it"),
      result("TaskCreate", "Task #3 created successfully: Drop me"),
      call("TaskUpdate", { taskId: "1", status: "in_progress" }),
      call("TaskUpdate", { taskId: "1", status: "completed" }),
      call("TaskUpdate", { taskId: "2", subject: "Render the list" }),
      call("TaskUpdate", { taskId: "3", status: "deleted" }),
    ]);
    expect(todos).toEqual([
      { id: "1", text: "Write the parser", status: "completed" },
      { id: "2", text: "Render the list", status: "pending" },
    ]);
  });
});
