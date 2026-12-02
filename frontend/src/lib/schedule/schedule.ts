// Schedules: how their timing is shown and edited.

import type { ScheduleIn, ScheduleOut } from "@/lib/api";

export type ScheduleMode = "every" | "daily";
export type ScheduleUnit = "minutes" | "hours";

export interface TimingForm {
  mode: ScheduleMode;
  amount: number;
  unit: ScheduleUnit;
  dailyAt: string;
}

type Timing = Pick<ScheduleIn, "every_minutes" | "daily_at">;
type Hours = Pick<ScheduleIn, "active_from" | "active_to" | "weekdays_only">;

const HH_MM = /^([01]\d|2[0-3]):[0-5]\d$/;

export const MIN_EVERY_MINUTES = 5;
export const MAX_EVERY_MINUTES = 7 * 24 * 60;

export function timingToForm(t: Timing): TimingForm {
  if (t.daily_at)
    return { mode: "daily", amount: 1, unit: "hours", dailyAt: t.daily_at };
  const minutes = t.every_minutes ?? 60;
  const hours = minutes % 60 === 0;
  return {
    mode: "every",
    amount: hours ? minutes / 60 : minutes,
    unit: hours ? "hours" : "minutes",
    dailyAt: "09:00",
  };
}

function everyMinutes(f: TimingForm): number {
  return Math.round(f.amount * (f.unit === "hours" ? 60 : 1));
}

export function timingFromForm(f: TimingForm): Timing {
  if (f.mode === "daily") return { every_minutes: null, daily_at: f.dailyAt };
  return { every_minutes: everyMinutes(f), daily_at: null };
}

/** Why the timing cannot be saved, or null when it is fine. */
export function timingProblem(f: TimingForm): string | null {
  if (f.mode === "daily")
    return HH_MM.test(f.dailyAt) ? null : "A time of day, HH:MM";
  const minutes = everyMinutes(f);
  if (
    !Number.isFinite(minutes) ||
    minutes < MIN_EVERY_MINUTES ||
    minutes > MAX_EVERY_MINUTES
  ) {
    return "Between 5 minutes and 7 days";
  }
  return null;
}

/** "Every 30 min", "Every 2 h", "Daily at 09:00". */
export function timingLabel(t: Timing): string {
  if (t.daily_at) return `Daily at ${t.daily_at}`;
  const minutes = t.every_minutes ?? 0;
  return minutes % 60 === 0
    ? `Every ${minutes / 60} h`
    : `Every ${minutes} min`;
}

/** Why the active hours cannot be saved, or null when they are fine (or not set). */
export function hoursProblem(
  from: string | null,
  to: string | null,
): string | null {
  if (from === null && to === null) return null;
  const start = from ?? "";
  const end = to ?? "";
  if (!HH_MM.test(start) || !HH_MM.test(end)) return "Two times of day, HH:MM";
  return start < end ? null : "The start comes before the end, on the same day";
}

/** The timing, then its active hours and days: "Every 15 min · 07:00-20:00 · Mon-Fri". */
export function scheduleLabel(t: Timing & Hours): string {
  const parts = [timingLabel(t)];
  if (t.every_minutes && t.active_from && t.active_to)
    parts.push(`${t.active_from}-${t.active_to}`);
  if (t.weekdays_only) parts.push("Mon-Fri");
  return parts.join(" · ");
}

/** Shortest and longest time a run may be given, in minutes (the API's bounds). */
export const RUN_MINUTES = { min: 5, max: 24 * 60 };

/** Why a run's longest time cannot be saved, or ``null`` (none set is fine: no limit). */
export function runMinutesProblem(minutes: number | null): string | null {
  if (minutes === null) return null;
  if (
    !Number.isInteger(minutes) ||
    minutes < RUN_MINUTES.min ||
    minutes > RUN_MINUTES.max
  )
    return `${RUN_MINUTES.min} to ${RUN_MINUTES.max} minutes, or empty for no limit`;
  return null;
}

/** What the API takes back from a schedule: a save replaces the whole of it. */
export function scheduleIn(s: ScheduleIn): ScheduleIn {
  const {
    agent_id,
    every_minutes,
    daily_at,
    enabled,
    active_from,
    active_to,
    weekdays_only,
    change_command,
    max_run_minutes,
  } = s;
  return {
    agent_id,
    every_minutes,
    daily_at,
    enabled,
    active_from,
    active_to,
    weekdays_only,
    change_command,
    max_run_minutes,
  };
}

export function sameSchedule(a: ScheduleIn, b: ScheduleIn): boolean {
  return JSON.stringify(scheduleIn(a)) === JSON.stringify(scheduleIn(b));
}

/** "Last skipped 10:35: nothing changed", while that skip is newer than its last firing; else null. */
export function lastSkipped(
  s: Pick<ScheduleOut, "fired_at" | "skipped_at">,
): string | null {
  if (!s.skipped_at) return null;
  if (s.fired_at && Date.parse(s.fired_at) > Date.parse(s.skipped_at))
    return null;
  const at = new Date(s.skipped_at).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  return `Last skipped ${at}: nothing changed`;
}
