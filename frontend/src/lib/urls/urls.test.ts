import { analyticsUrl, sessionsUrl } from "@/lib/urls";

describe("sessionsUrl", () => {
  it("opens the conversation of a session", () => {
    expect(sessionsUrl(42)).toBe("/sessions?session=42");
  });

  it("is the plain list without a session", () => {
    expect(sessionsUrl(null)).toBe("/sessions");
    // Ids start at 1: 0 means none.
    expect(sessionsUrl(0)).toBe("/sessions");
  });

  it("keeps the repository it lists, with the open conversation", () => {
    expect(sessionsUrl(null, "/w/app")).toBe("/sessions?project=%2Fw%2Fapp");
    expect(sessionsUrl(42, "/w/app")).toBe("/sessions?project=%2Fw%2Fapp&session=42");
  });
});

describe("analyticsUrl", () => {
  it("names the period unless it is the default", () => {
    expect(analyticsUrl({ days: 7 })).toBe("/analytics?days=7");
    expect(analyticsUrl({ days: 30 })).toBe("/analytics");
    expect(analyticsUrl({ from: "2026-10-01", to: "2026-10-03" })).toBe("/analytics?from=2026-10-01&to=2026-10-03");
  });
});
