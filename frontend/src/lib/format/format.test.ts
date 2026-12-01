import { spanSeconds, formatCompact, formatCost, formatFull, formatShare, initials, modelName, relativeTime, repoOf, sessionName, shortPath } from "@/lib/format";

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

  it("measures the seconds between two moments", () => {
    const start = "2026-11-17T10:00:00Z";
    expect(spanSeconds(start, "2026-11-17T10:01:30Z")).toBe(90);
    expect(spanSeconds(null, start)).toBeNull();
    expect(spanSeconds(start, null)).toBeNull();
    expect(spanSeconds("2026-11-17T11:00:00Z", start)).toBeNull(); // end before start
    expect(spanSeconds("not a date", start)).toBeNull();
  });

  it("names models", () => {
    expect(modelName("claude-opus-5-5")).toBe("Opus 5.5");
    expect(modelName("claude-haiku-5-5-20261001")).toBe("Haiku 5.5");
    expect(modelName("claude-sonnet-5")).toBe("Sonnet 5");
    expect(modelName("opencode/big-pickle")).toBe("big-pickle");
    expect(modelName("github-copilot/claude-sonnet-5.5")).toBe("Sonnet 5.5");
    expect(modelName("gpt-x")).toBe("gpt-x");
    expect(modelName("gpt-6.2-sol")).toBe("GPT-6.2-Sol");
    expect(modelName("openai-codex/gpt-5.5")).toBe("GPT-5.5");
    expect(modelName(null)).toBe("-");
  });

  it("shortens paths", () => {
    expect(shortPath(null)).toBe("-");
    expect(shortPath("/Users/ada/Projects/acme/v2")).toBe("acme/v2");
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

describe("repoOf", () => {
  it("counts a run's worktree as its repository", () => {
    expect(repoOf("/w/app/.charles/worktrees/run-7")).toBe("/w/app");
    expect(repoOf("/w/app")).toBe("/w/app");
    expect(repoOf("/w/app-feat")).toBe("/w/app-feat");
    expect(repoOf(null)).toBeNull();
  });
});
