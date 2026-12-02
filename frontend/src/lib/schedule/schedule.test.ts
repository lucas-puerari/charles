import { untilTime } from "@/lib/format";
import { SCHEDULE } from "@/test-utils/agents";
import {
  hoursProblem,
  lastSkipped,
  sameSchedule,
  scheduleIn,
  scheduleLabel,
  timingFromForm,
  timingLabel,
  timingProblem,
  timingToForm,
} from "./schedule";

describe("schedule timing", () => {
  it("round-trips between the API and the form", () => {
    expect(timingToForm({ every_minutes: 120, daily_at: null })).toMatchObject({ mode: "every", amount: 2, unit: "hours" });
    expect(timingToForm({ every_minutes: 45, daily_at: null })).toMatchObject({ mode: "every", amount: 45, unit: "minutes" });
    expect(timingToForm({ every_minutes: null, daily_at: "07:30" })).toMatchObject({ mode: "daily", dailyAt: "07:30" });
    expect(timingToForm({ every_minutes: null, daily_at: null })).toMatchObject({ mode: "every", amount: 1, unit: "hours" });
    const base = { amount: 2, unit: "hours" as const, dailyAt: "07:30" };
    expect(timingFromForm({ ...base, mode: "every" })).toEqual({ every_minutes: 120, daily_at: null });
    expect(timingFromForm({ ...base, mode: "every", unit: "minutes" })).toEqual({ every_minutes: 2, daily_at: null });
    expect(timingFromForm({ ...base, mode: "daily" })).toEqual({ every_minutes: null, daily_at: "07:30" });
  });

  it("explains what cannot be saved", () => {
    const base = { mode: "every" as const, unit: "minutes" as const, dailyAt: "09:00" };
    expect(timingProblem({ ...base, amount: 30 })).toBeNull();
    expect(timingProblem({ ...base, amount: 4 })).toMatch(/5 minutes/);
    expect(timingProblem({ ...base, amount: 200, unit: "hours" })).toMatch(/7 days/);
    expect(timingProblem({ ...base, amount: Number.NaN })).not.toBeNull();
    expect(timingProblem({ ...base, mode: "daily", amount: 1, dailyAt: "25:00" })).toMatch(/HH:MM/);
    expect(timingProblem({ ...base, mode: "daily", amount: 1, dailyAt: "23:59" })).toBeNull();
  });

  it("labels", () => {
    expect(timingLabel({ every_minutes: 30, daily_at: null })).toBe("Every 30 min");
    expect(timingLabel({ every_minutes: 120, daily_at: null })).toBe("Every 2 h");
    expect(timingLabel({ every_minutes: null, daily_at: "09:00" })).toBe("Daily at 09:00");
    expect(timingLabel({ every_minutes: null, daily_at: null })).toBe("Every 0 h"); // no timing at all
  });

  it("active hours: both or neither, in order on the same day", () => {
    expect(hoursProblem(null, null)).toBeNull();
    expect(hoursProblem("07:00", "20:00")).toBeNull();
    expect(hoursProblem("07:00", null)).toMatch(/HH:MM/);
    expect(hoursProblem(null, "20:00")).toMatch(/HH:MM/);
    expect(hoursProblem("07:00", "")).toMatch(/HH:MM/);
    expect(hoursProblem("20:00", "07:00")).toMatch(/before the end/);
    expect(hoursProblem("07:00", "07:00")).toMatch(/before the end/);
  });

  it("labels the active hours and days next to the timing", () => {
    const hours = { active_from: "07:00", active_to: "20:00", weekdays_only: true };
    expect(scheduleLabel({ every_minutes: 15, daily_at: null, ...hours })).toBe("Every 15 min · 07:00-20:00 · Mon-Fri");
    expect(scheduleLabel({ every_minutes: null, daily_at: "09:00", ...hours })).toBe("Daily at 09:00 · Mon-Fri");
    expect(scheduleLabel({ every_minutes: 60, daily_at: null, active_from: null, active_to: null, weekdays_only: false })).toBe(
      "Every 1 h",
    );
  });

  it("sends a schedule back whole, and tells whether it changed", () => {
    const back = scheduleIn({ ...SCHEDULE, weekdays_only: true });
    expect(back).toEqual({
      agent_id: 3,
      every_minutes: null,
      daily_at: "02:00",
      enabled: true,
      active_from: null,
      active_to: null,
      weekdays_only: true,
      change_command: null,
      max_run_minutes: null,
    });
    expect(sameSchedule(back, { ...back })).toBe(true);
    expect(sameSchedule(back, { ...back, weekdays_only: false })).toBe(false);
  });

  it("says when a time was last skipped, while that is newer than its last run", () => {
    expect(lastSkipped({ fired_at: "2026-11-17T09:00:00Z", skipped_at: null })).toBeNull();
    expect(lastSkipped({ fired_at: "2026-11-17T10:00:00Z", skipped_at: "2026-11-17T09:30:00Z" })).toBeNull();
    const skipped = new Date("2026-11-17T10:35:00Z");
    const at = `${String(skipped.getHours()).padStart(2, "0")}:${String(skipped.getMinutes()).padStart(2, "0")}`;
    expect(lastSkipped({ fired_at: "2026-11-17T10:00:00Z", skipped_at: skipped.toISOString() })).toBe(
      `Last skipped ${at}: nothing changed`,
    );
    expect(lastSkipped({ fired_at: null, skipped_at: skipped.toISOString() })).toBe(`Last skipped ${at}: nothing changed`);
  });

  it("time until the next run", () => {
    const now = new Date("2026-11-17T10:00:00Z");
    expect(untilTime(null, now)).toBe("-");
    expect(untilTime("2026-11-17T09:59:00Z", now)).toBe("due");
    expect(untilTime("2026-11-17T10:00:20Z", now)).toBe("in 1m");
    expect(untilTime("2026-11-17T10:30:00Z", now)).toBe("in 30m");
    expect(untilTime("2026-11-17T13:00:00Z", now)).toBe("in 3h");
    expect(untilTime("2026-11-19T10:00:00Z", now)).toBe("in 2d");
    expect(untilTime("2026-11-17T10:30:00Z")).toBe("due"); // default: real clock, that date is past
  });
});
