import { describe, expect, it } from "vitest";

import { proposal } from "@/test-utils/proposals";

import { decisionOf, lastAgentWords, proposalState } from "./state";

describe("proposal state", () => {
  it("says where a decision stands", () => {
    expect(proposalState(proposal())).toBe("new");
    expect(proposalState(proposal({ status: "answered" }))).toBe("working");
    expect(proposalState(proposal({ status: "resolved" }))).toBe("closed");
    const replied = proposal({
      messages: [
        { role: "user", text: "Option 1", at: "t1" },
        { role: "agent", text: "Done  in\nthe thread", at: "t2" },
      ],
    });
    expect(proposalState(replied)).toBe("replied");
    expect(lastAgentWords(replied)).toBe("Done in the thread");
    expect(lastAgentWords(proposal())).toBeNull();
  });

  it("reads what was decided: the last answer and the close", () => {
    expect(decisionOf(proposal())).toEqual({ answer: null, closing: null });
    const closing = { role: "agent" as const, text: "Fixed", at: "t3", closed: true };
    const done = proposal({ messages: [{ role: "user", text: "A", at: "t1" }, { role: "user", text: "B", at: "t2" }, closing] });
    expect(decisionOf(done)).toEqual({ answer: { role: "user", text: "B", at: "t2" }, closing });
  });
});
