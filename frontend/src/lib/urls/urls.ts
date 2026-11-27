// Links into the console that carry state in the query string, so they can be shared and survive a reload.

/** ``/sessions``, with ``session`` when its conversation is open and ``project`` when it lists one repository's. */
export function sessionsUrl(sessionId: number | null, project: string | null = null): string {
  const q = new URLSearchParams();
  if (project) q.set("project", project);
  if (sessionId) q.set("session", String(sessionId));
  const query = q.toString();
  return query ? `/sessions?${query}` : "/sessions";
}

/** ``/analytics`` for a period of ``days``; the default period (30) leaves the query string out. */
export function analyticsUrl(days: number): string {
  return days === 30 ? "/analytics" : `/analytics?days=${String(days)}`;
}
