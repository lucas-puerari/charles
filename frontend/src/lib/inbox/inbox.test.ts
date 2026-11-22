import type { ItemOut } from "@/lib/api";
import { presented } from "@/test-utils/items";
import { NO_FILTER, filterOptions, isFiltered, loadJson, matches, saveJson, snoozePresets } from "./inbox";

const item = (over: Partial<ItemOut> = {}): ItemOut => presented({
  id: 1,
  source: "gitlab",
  kind: "review_requested",
  title: "Add retries",
  url: null,
  project: "g/app",
  state: "open",
  snooze_until: null,
  payload: { ref: "g/app!7", author: "ana" },
  first_seen_at: "",
  updated_at: "",
  run: null,
  actions: [],
  unread: false,
  ...over,
});

describe("inbox filters", () => {
  it("match on project, source and text", () => {
    expect(isFiltered(NO_FILTER)).toBe(false);
    expect(isFiltered({ ...NO_FILTER, q: "  " })).toBe(false);
    expect(matches(item(), NO_FILTER)).toBe(true);
    expect(matches(item(), { ...NO_FILTER, project: "g/app" })).toBe(true);
    expect(matches(item(), { ...NO_FILTER, project: "g/other" })).toBe(false);
    expect(matches(item(), { ...NO_FILTER, source: "GitLab" })).toBe(true);
    expect(matches(item({ source: "jira" }), { ...NO_FILTER, source: "jira" })).toBe(true);
    expect(matches(item(), { ...NO_FILTER, source: "Notion" })).toBe(false);
    for (const q of ["RETRIES", "!7", "ana", "g/app"]) expect(matches(item(), { ...NO_FILTER, q })).toBe(true);
    expect(matches(item({ payload: { page: "Spec" } }), { ...NO_FILTER, q: "spec" })).toBe(true);
    expect(matches(item(), { ...NO_FILTER, q: "nope" })).toBe(false);
    expect(
      filterOptions([item(), item({ project: null, source: "notion_docs" }), item({ project: "a/b" }), item({ source: "jira" })]),
    ).toEqual({
      projects: ["a/b", "g/app"],
      sources: ["GitLab", "Notion", "jira"], // a source without a label is listed by its key
    });
  });
});

describe("snooze presets", () => {
  it("offer the evening only before 17:00, and the next Monday", () => {
    const morning = new Date(2026, 10, 17, 10, 0); // a Tuesday
    const labels = snoozePresets(morning).map((p) => p.label);
    expect(labels).toEqual(["1 hour", "3 hours", "This evening", "Tomorrow 9:00", "Monday 9:00"]);
    const [hour, , evening, tomorrow, monday] = snoozePresets(morning).map((p) => p.until) as [Date, Date, Date, Date, Date];
    expect(hour.getTime() - morning.getTime()).toBe(3600_000);
    expect([evening.getHours(), evening.getDate()]).toEqual([18, 17]);
    expect([tomorrow.getHours(), tomorrow.getDate()]).toEqual([9, 18]);
    expect([monday.getDay(), monday.getDate(), monday.getHours()]).toEqual([1, 23, 9]);
    const lateMonday = new Date(2026, 10, 23, 19, 0);
    expect(snoozePresets(lateMonday).map((p) => p.label)).not.toContain("This evening");
    expect(snoozePresets(lateMonday).at(-1)?.until.getDate()).toBe(30); // a week later, not today
    expect(snoozePresets().length).toBeGreaterThanOrEqual(4);
  });
});

describe("storage", () => {
  afterEach(() => vi.restoreAllMocks());

  it("remembers preferences and survives blocked storage", () => {
    saveJson("k", { a: 2 });
    expect(loadJson("k", { a: 1, b: 1 })).toEqual({ a: 2, b: 1 });
    expect(loadJson("missing", { a: 1 })).toEqual({ a: 1 });
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(loadJson("k", { a: 1 })).toEqual({ a: 1 });
    expect(() => saveJson("k", 1)).not.toThrow();
  });
});
