import { sessionsUrl } from "@/lib/urls";

describe("sessionsUrl", () => {
  it("opens the conversation of a session", () => {
    expect(sessionsUrl(42)).toBe("/sessions?session=42");
  });

  it("is the plain list without a session", () => {
    expect(sessionsUrl(null)).toBe("/sessions");
    // Ids start at 1: 0 means none.
    expect(sessionsUrl(0)).toBe("/sessions");
  });
});
