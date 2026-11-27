import type { ConversationEntry } from "@/lib/api";
import { inputOf, str, type Fields } from "@/lib/toolCalls";

export type TodoStatus = "pending" | "in_progress" | "completed" | "cancelled";

export interface Todo {
  id: string;
  text: string;
  status: TodoStatus;
}

const STATUSES: readonly string[] = ["pending", "in_progress", "completed", "cancelled"];
const statusOf = (value: unknown): TodoStatus =>
  typeof value === "string" && STATUSES.includes(value) ? (value as TodoStatus) : "pending";

/** How Claude answers ``TaskCreate``: the id it gave the task and its subject. */
const CREATED = /^Task #(\S+) created successfully: (.*)$/m;

/**
 * The agent's task list as it stands after ``entries``, or null when the agent never kept one.
 * A whole list (Claude's older ``TodoWrite``, opencode's ``todowrite``, codex's ``update_plan``) replaces the one
 * before it; Claude's
 * ``TaskCreate`` adds a task (its id is only in the answer) and ``TaskUpdate`` changes or deletes one.
 */
export function todosOf(entries: Pick<ConversationEntry, "kind" | "tool" | "text">[]): Todo[] | null {
  let todos: Todo[] | null = null;
  for (const e of entries) {
    const tool = e.tool?.toLowerCase();
    if (e.kind === "tool_result" && tool === "taskcreate") {
      const created = CREATED.exec(e.text);
      if (created) todos = [...(todos ?? []), { id: String(created[1]), text: String(created[2]), status: "pending" }];
      continue;
    }
    if (e.kind !== "tool_call") continue;
    const input = inputOf(e.text);
    if (!input) continue;
    const list = tool === "update_plan" ? input.plan : tool === "todowrite" ? input.todos : undefined;
    if (Array.isArray(list)) {
      todos = list.flatMap((t, i): Todo[] => {
        const fields = t && typeof t === "object" ? (t as Fields) : {};
        const text = str(fields, "content", "subject", "step");
        return text === null ? [] : [{ id: String(i), text, status: statusOf(fields.status) }];
      });
    } else if (tool === "taskupdate" && todos) {
      const id = String(input.taskId);
      if (input.status === "deleted") {
        todos = todos.filter((t) => t.id !== id);
      } else {
        const subject = str(input, "subject");
        todos = todos.map((t) =>
          t.id === id
            ? { ...t, text: subject ?? t.text, status: input.status === undefined ? t.status : statusOf(input.status) }
            : t,
        );
      }
    }
  }
  return todos;
}
