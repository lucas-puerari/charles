// Schedules: how their timing is shown and edited.

import type { ScheduleIn } from "@/lib/api";

export type ScheduleMode = "every" | "daily";
export type ScheduleUnit = "minutes" | "hours";

export interface TimingForm {
  mode: ScheduleMode;
  amount: number;
  unit: ScheduleUnit;
  dailyAt: string;
}

type Timing = Pick<ScheduleIn, "every_minutes" | "daily_at">;

export const MIN_EVERY_MINUTES = 5;
export const MAX_EVERY_MINUTES = 7 * 24 * 60;

export function timingToForm(t: Timing): TimingForm {
  if (t.daily_at) return { mode: "daily", amount: 1, unit: "hours", dailyAt: t.daily_at };
  const minutes = t.every_minutes ?? 60;
  const hours = minutes % 60 === 0;
  return { mode: "every", amount: hours ? minutes / 60 : minutes, unit: hours ? "hours" : "minutes", dailyAt: "09:00" };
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
  if (f.mode === "daily") return /^([01]\d|2[0-3]):[0-5]\d$/.test(f.dailyAt) ? null : "A time of day, HH:MM";
  const minutes = everyMinutes(f);
  if (!Number.isFinite(minutes) || minutes < MIN_EVERY_MINUTES || minutes > MAX_EVERY_MINUTES) {
    return "Between 5 minutes and 7 days";
  }
  return null;
}

/** "Every 30 min", "Every 2 h", "Daily at 09:00". */
export function timingLabel(t: Timing): string {
  if (t.daily_at) return `Daily at ${t.daily_at}`;
  const minutes = t.every_minutes ?? 0;
  return minutes % 60 === 0 ? `Every ${minutes / 60} h` : `Every ${minutes} min`;
}
