// What the Analytics page computes from GET /api/insights: periods, rates, deltas, durations and chart scales.

/** The periods the page offers, in days; 30 when the URL names none or another. */
export const PERIODS = [7, 30, 90] as const;
export type Period = (typeof PERIODS)[number];
export const DEFAULT_PERIOD: Period = 30;

export function parsePeriod(param: string | null): Period {
  const days = Number(param);
  return PERIODS.find((p) => p === days) ?? DEFAULT_PERIOD;
}

/** ``part`` of ``whole``, or null when there is no whole to speak of. */
export function rate(part: number, whole: number): number | null {
  return whole > 0 ? part / whole : null;
}

export function formatRate(value: number | null): string {
  return value === null ? "-" : `${Math.round(value * 100)}%`;
}

/** Change from ``previous`` to ``current``: "+12%", "-8%", "new" when there was nothing before, null when both are 0. */
export function formatDelta(current: number, previous: number): string | null {
  if (previous === 0) return current === 0 ? null : "new";
  const change = Math.round(((current - previous) / previous) * 100);
  return `${change > 0 ? "+" : ""}${String(change)}%`;
}

/** A duration in its two largest units: "45s", "12m", "3h 40m", "2d 4h"; "-" when unknown. */
export function formatDuration(seconds: number | null): string {
  if (seconds === null) return "-";
  const s = Math.round(seconds);
  if (s < 60) return `${String(s)}s`;
  const m = Math.round(s / 60);
  if (m < 60) return `${String(m)}m`;
  const h = Math.floor(m / 60);
  if (h < 24) return m % 60 ? `${String(h)}h ${String(m % 60)}m` : `${String(h)}h`;
  const d = Math.floor(h / 24);
  return h % 24 ? `${String(d)}d ${String(h % 24)}h` : `${String(d)}d`;
}

/** Local ISO date (YYYY-MM-DD) of ``date``, as the API keys its days. */
export function isoDay(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${String(date.getFullYear())}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** The ``days`` local days that end with ``today``, oldest first, each with its row when there is one. */
export function fillDays<T extends { day: string }>(rows: readonly T[], days: number, today: Date): { day: string; row: T | undefined }[] {
  const byDay = new Map(rows.map((r) => [r.day, r]));
  return Array.from({ length: days }, (_, i) => {
    const date = new Date(today.getFullYear(), today.getMonth(), today.getDate() - (days - 1 - i));
    const day = isoDay(date);
    return { day, row: byDay.get(day) };
  });
}

const DAY_LABEL = new Intl.DateTimeFormat("en", { month: "short", day: "numeric" });

/** "Nov 27" for "2026-11-27" (read as a local date). */
export function formatDay(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number) as [number, number, number];
  return DAY_LABEL.format(new Date(y, m - 1, d));
}

/**
 * A round top for an axis that reaches ``max``, and its ticks from 0: 1, 2 or 5 times a power of ten per step.
 * An empty chart (``max`` 0) still gets an axis to 1.
 */
export function niceTicks(max: number, count = 4): number[] {
  const raw = Math.max(max, 1e-9) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 5].find((f) => f * power >= raw) ?? 10) * power;
  const top = max > 0 ? Math.ceil(max / step - 1e-9) * step : 1;
  const unit = max > 0 ? step : 1 / count;
  const ticks: number[] = [];
  for (let t = 0; t <= top + unit / 2; t += unit) ticks.push(Number(t.toPrecision(12)));
  return ticks;
}

/** The repository a project path names: its last folder ("/work/charles" is "charles"). */
export function projectName(path: string): string {
  return path.split("/").filter(Boolean).at(-1) ?? path;
}

/** Share of the input the model read from cache instead of sending again: the higher, the cheaper the context. */
export function cacheShare(u: { tokens_in: number; cache_read: number; cache_write: number }): number | null {
  return rate(u.cache_read, u.tokens_in + u.cache_read + u.cache_write);
}

/** Dollars for charts: whole when round or large ("$0", "$120"), else cents ("$1.25"). */
export function formatMoney(usd: number): string {
  return `$${usd.toFixed(Number.isInteger(usd) || usd >= 100 ? 0 : 2)}`;
}
