import {
  cacheShare,
  dayDate,
  fillDays,
  formatDay,
  formatDelta,
  formatDuration,
  formatMoney,
  formatRate,
  isoDay,
  moveRange,
  niceTicks,
  parseDay,
  parsePeriod,
  periodDays,
  periodQuery,
  projectName,
  rate,
  spanDays,
} from "@/lib/insights";

describe("insights", () => {
  it("reads the period from the URL: a whole range in order and at most a year long, else a preset, else 30 days", () => {
    const read = (query: string) => parsePeriod(new URLSearchParams(query));
    expect(read("days=7")).toEqual({ days: 7 });
    expect(read("days=90")).toEqual({ days: 90 });
    expect(read("days=12")).toEqual({ days: 30 });
    expect(read("")).toEqual({ days: 30 });
    expect(read("from=2026-10-01&to=2026-10-03&days=7")).toEqual({ from: "2026-10-01", to: "2026-10-03" });
    expect(read("from=2026-10-01&to=2026-10-01")).toEqual({ from: "2026-10-01", to: "2026-10-01" });
    expect(read("from=2026-10-01&days=7")).toEqual({ days: 7 }); // half a range
    expect(read("to=2026-10-01")).toEqual({ days: 30 });
    expect(read("from=2026-10-03&to=2026-10-01")).toEqual({ days: 30 }); // out of order
    expect(read("from=2026-02-30&to=2026-03-01")).toEqual({ days: 30 }); // no such day
    expect(read("from=2026-10-01&to=oct")).toEqual({ days: 30 });
    expect(read("from=2025-01-01&to=2026-01-01")).toEqual({ from: "2025-01-01", to: "2026-01-01" }); // 366 days
    expect(read("from=2025-01-01&to=2026-01-02")).toEqual({ days: 30 }); // 367
  });

  it("names a period in a query string and by its first and last day", () => {
    expect(periodQuery({ days: 7 })).toBe("days=7");
    expect(periodQuery({ from: "2026-10-01", to: "2026-10-03" })).toBe("from=2026-10-01&to=2026-10-03");
    expect(periodDays({ days: 7 }, new Date(2026, 2, 3))).toEqual({ from: "2026-02-25", to: "2026-03-03" });
    expect(periodDays({ from: "2026-10-01", to: "2026-10-03" }, new Date(2026, 2, 3))).toEqual({ from: "2026-10-01", to: "2026-10-03" });
    expect(spanDays(new Date(2026, 9, 1), new Date(2026, 9, 3))).toBe(3);
    expect(dayDate("2026-11-05")).toEqual(new Date(2026, 10, 5));
    expect(parseDay("2026-11-05")).toEqual(new Date(2026, 10, 5));
    expect(parseDay("")).toBeNull();
  });

  it("moves one end of a range, the other following to keep it in order and at most a year long", () => {
    const range = { from: "2026-10-10", to: "2026-10-20" };
    expect(moveRange(range, "from", "2026-10-12")).toEqual({ from: "2026-10-12", to: "2026-10-20" });
    expect(moveRange(range, "from", "2026-10-25")).toEqual({ from: "2026-10-25", to: "2026-10-25" }); // past the end
    expect(moveRange(range, "from", "2025-01-01")).toEqual({ from: "2025-01-01", to: "2026-01-01" }); // a year at most
    expect(moveRange(range, "to", "2026-10-15")).toEqual({ from: "2026-10-10", to: "2026-10-15" });
    expect(moveRange(range, "to", "2026-10-05")).toEqual({ from: "2026-10-05", to: "2026-10-05" }); // before the start
    expect(moveRange(range, "to", "2027-12-31")).toEqual({ from: "2026-12-31", to: "2027-12-31" });
    expect(moveRange(range, "to", "")).toBeNull(); // half typed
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
