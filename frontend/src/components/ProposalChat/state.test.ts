import { describe, expect, it } from "vitest";

import { proposal } from "@/test-utils/proposals";

import { decisionOf, lastAgentWords, proposalState, waitingOn } from "./state";

describe("proposal state", () => {
  it("says where a decision stands", () => {
    expect(proposalState(proposal())).toBe("new");
    expect(proposalState(proposal({ status: "answered" }))).toBe("working");
    expect(proposalState(proposal({ status: "resolved" }))).toBe("closed");
    expect(proposalState(proposal({ status: "waiting" }))).toBe("waiting");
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

  it("reads what a waiting decision waits on", () => {
    expect(waitingOn(proposal({ status: "waiting", messages: [
        { role: "user", text: "Option 1", at: "2026-11-17T08:10:00Z" },
        { role: "agent", text: "Waiting on: merge of g/lib!156\n by a maintainer", at: "2026-11-17T08:12:00Z", waiting: true },
        { role: "agent", text: "Opened g/lib!156.", at: "2026-11-17T08:13:00Z", run_id: 3 },
      ] }))).toBe("merge of g/lib!156 by a maintainer");
    expect(waitingOn(proposal({ status: "waiting" }))).toBeNull();
    expect(waitingOn(proposal({ messages: [
        { role: "user", text: "Option 1", at: "2026-11-17T08:10:00Z" },
        { role: "agent", text: "Waiting on: merge of g/lib!156\n by a maintainer", at: "2026-11-17T08:12:00Z", waiting: true },
        { role: "agent", text: "Opened g/lib!156.", at: "2026-11-17T08:13:00Z", run_id: 3 },
      ] }))).toBeNull(); // open again: it no longer waits
  });

  it("reads what was decided: the last answer and the close", () => {
    expect(decisionOf(proposal())).toEqual({ answer: null, closing: null });
    const closing = { role: "agent" as const, text: "Fixed", at: "t3", closed: true };
    const done = proposal({ messages: [{ role: "user", text: "A", at: "t1" }, { role: "user", text: "B", at: "t2" }, closing] });
    expect(decisionOf(done)).toEqual({ answer: { role: "user", text: "B", at: "t2" }, closing });
  });
});
