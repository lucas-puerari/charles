// Links into the console that carry state in the query string, so they can be shared and survive a reload.

import { DEFAULT_PERIOD, periodQuery, type Period } from "@/lib/insights";

/** ``/sessions``, with ``session`` when its conversation is open and ``project`` when it lists one repository's. */
export function sessionsUrl(sessionId: number | null, project: string | null = null): string {
  const q = new URLSearchParams();
  if (project) q.set("project", project);
  if (sessionId) q.set("session", String(sessionId));
  const query = q.toString();
  return query ? `/sessions?${query}` : "/sessions";
}

/** ``/analytics`` for ``period``; the default period (the last 30 days) leaves the query string out. */
export function analyticsUrl(period: Period): string {
  return "days" in period && period.days === DEFAULT_PERIOD ? "/analytics" : `/analytics?${periodQuery(period)}`;
}
