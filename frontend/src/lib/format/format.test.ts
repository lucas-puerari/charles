import { formatCompact, formatCost, formatFull, formatShare, initials, modelName, relativeTime, sessionName, shortPath } from "@/lib/format";

describe("format", () => {
  it("names a session by its title, else its first prompt, else untitled", () => {
    expect(sessionName({ title: "Fix login", first_prompt: "ignored" })).toEqual({ text: "Fix login", fallback: false });
    expect(sessionName({ title: null, first_prompt: "fix the login bug" })).toEqual({ text: "fix the login bug", fallback: true });
    expect(sessionName({ title: null })).toEqual({ text: "Untitled session", fallback: true });
  });

  it("formats numbers", () => {
    expect(formatCompact(17_230_000_000)).toBe("17.2B");
    expect(formatFull(1234)).toBe("1,234");
    expect(formatShare(0.337)).toBe("33.7%");
    expect(formatCost(0)).toBe("-");
    expect(formatCost(106.2)).toBe("$106.20");
  });

  it("formats relative time", () => {
    const now = new Date("2026-11-17T12:00:00Z");
    expect(relativeTime(null, now)).toBe("-");
    expect(relativeTime("2026-11-17T11:59:30Z", now)).toBe("now");
    expect(relativeTime("2026-11-17T11:30:00Z", now)).toBe("30m ago");
    expect(relativeTime("2026-11-17T09:00:00Z", now)).toBe("3h ago");
    expect(relativeTime("2026-11-15T12:00:00Z", now)).toBe("2d ago");
    expect(relativeTime("2026-11-17T09:00:00Z")).toMatch(/ago|now/);
  });

  it("names models", () => {
    expect(modelName("claude-opus-5-5")).toBe("Opus 5.5");
    expect(modelName("claude-haiku-5-5-20261001")).toBe("Haiku 5.5");
    expect(modelName("claude-sonnet-5")).toBe("Sonnet 5");
    expect(modelName("opencode/big-pickle")).toBe("big-pickle");
    expect(modelName("github-copilot/claude-sonnet-5.5")).toBe("Sonnet 5.5");
    expect(modelName("gpt-x")).toBe("gpt-x");
    expect(modelName(null)).toBe("-");
  });

  it("shortens paths", () => {
    expect(shortPath(null)).toBe("-");
    expect(shortPath("/Users/lucas/Projects/intella/v2")).toBe("intella/v2");
    expect(shortPath("/")).toBe("/");
  });

  it("takes the initials of a name or a username", () => {
    expect(initials("mario.rossi")).toBe("MR");
    expect(initials("Mario De Rossi")).toBe("MR"); // first and last word
    expect(initials("ana_b")).toBe("AB");
    expect(initials("puerari")).toBe("P");
    expect(initials(" -_. ")).toBe("?");
  });
});
