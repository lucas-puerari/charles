import {
  cacheShare,
  fillDays,
  formatDay,
  formatDelta,
  formatDuration,
  formatMoney,
  formatRate,
  isoDay,
  niceTicks,
  parsePeriod,
  projectName,
  rate,
} from "@/lib/insights";

describe("insights", () => {
  it("reads the period from the URL, 30 days otherwise", () => {
    expect(parsePeriod("7")).toBe(7);
    expect(parsePeriod("90")).toBe(90);
    expect(parsePeriod("12")).toBe(30);
    expect(parsePeriod(null)).toBe(30);
  });

  it("gives rates only with a whole", () => {
    expect(rate(1, 4)).toBe(0.25);
    expect(rate(0, 0)).toBeNull();
    expect(formatRate(0.987)).toBe("99%");
    expect(formatRate(null)).toBe("-");
  });

  it("says how a value changed from the previous period", () => {
    expect(formatDelta(12, 10)).toBe("+20%");
    expect(formatDelta(8, 10)).toBe("-20%");
    expect(formatDelta(10, 10)).toBe("0%");
    expect(formatDelta(5, 0)).toBe("new");
    expect(formatDelta(0, 0)).toBeNull();
  });

  it("formats durations in their two largest units", () => {
    expect(formatDuration(null)).toBe("-");
    expect(formatDuration(44.6)).toBe("45s");
    expect(formatDuration(12 * 60)).toBe("12m");
    expect(formatDuration(3 * 3600)).toBe("3h");
    expect(formatDuration(3 * 3600 + 40 * 60)).toBe("3h 40m");
    expect(formatDuration(2 * 86400)).toBe("2d");
    expect(formatDuration(2 * 86400 + 4 * 3600)).toBe("2d 4h");
  });

  it("lists every day of the period, with its row when there is one", () => {
    const today = new Date(2026, 2, 1); // across the end of February
    const days = fillDays([{ day: "2026-02-28", n: 3 }], 3, today);
    expect(days.map((d) => d.day)).toEqual(["2026-02-27", "2026-02-28", "2026-03-01"]);
    expect(days.map((d) => d.row?.n)).toEqual([undefined, 3, undefined]);
    expect(isoDay(new Date(2026, 10, 5))).toBe("2026-11-05");
    expect(formatDay("2026-11-27")).toBe("Nov 27");
  });

  it("rounds an axis to clean ticks", () => {
    expect(niceTicks(7.3)).toEqual([0, 2, 4, 6, 8]);
    expect(niceTicks(150)).toEqual([0, 50, 100, 150]);
    expect(niceTicks(0.42)).toEqual([0, 0.2, 0.4, 0.6]);
    expect(niceTicks(10)).toEqual([0, 5, 10]);
    expect(niceTicks(0)).toEqual([0, 0.25, 0.5, 0.75, 1]);
    expect(niceTicks(900)).toEqual([0, 500, 1000]);
    expect(niceTicks(28)).toEqual([0, 10, 20, 30]);
  });

  it("formats dollars for charts", () => {
    expect(formatMoney(0)).toBe("$0");
    expect(formatMoney(1.234)).toBe("$1.23");
    expect(formatMoney(150.4)).toBe("$150");
  });

  it("names a project by its last folder", () => {
    expect(projectName("/work/charles")).toBe("charles");
    expect(projectName("(unknown)")).toBe("(unknown)");
    expect(projectName("/")).toBe("/");
  });

  it("measures how much input came from cache", () => {
    expect(cacheShare({ tokens_in: 10, cache_read: 80, cache_write: 10 })).toBe(0.8);
    expect(cacheShare({ tokens_in: 0, cache_read: 0, cache_write: 0 })).toBeNull();
  });
});
