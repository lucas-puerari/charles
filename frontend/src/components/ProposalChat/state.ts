import type { ProposalMessage, ProposalOut } from "@/lib/api";

/**
 * Where a decision stands for you:
 * - ``new``: an agent asks, nobody answered yet;
 * - ``replied``: you answered and the agent wrote back (a question, or what stops it): your turn again;
 * - ``working``: an agent is acting on your answer;
 * - ``closed``: decided, declined or settled.
 */
export type ProposalState = "new" | "replied" | "working" | "closed";

export function proposalState(p: ProposalOut): ProposalState {
  if (p.status === "resolved") return "closed";
  if (p.status === "answered") return "working";
  return p.messages.some((m) => m.role === "user") ? "replied" : "new";
}

/** The last thing the agent wrote back, on one line (null when it has not written yet). */
export function lastAgentWords(p: ProposalOut): string | null {
  const last = [...p.messages].reverse().find((m) => m.role === "agent");
  return last ? oneLine(last.text) : null;
}

/** What you answered last, and the message that closed it: what was decided. */
export function decisionOf(p: ProposalOut): { answer: ProposalMessage | null; closing: ProposalMessage | null } {
  const answers = p.messages.filter((m) => m.role === "user" && !m.closed);
  const closing = [...p.messages].reverse().find((m) => m.closed) ?? null;
  return { answer: answers.at(-1) ?? null, closing };
}

export function oneLine(text: string): string {
  return text.split(/\s+/).filter(Boolean).join(" ");
}
