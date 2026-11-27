// Links into the console that carry state in the query string, so they can be shared and survive a reload.

/** ``/sessions``, with ``session`` when its conversation is open. */
export function sessionsUrl(sessionId: number | null): string {
  return sessionId ? `/sessions?session=${sessionId}` : "/sessions";
}

/** ``/analytics`` for a period of ``days``; the default period (30) leaves the query string out. */
export function analyticsUrl(days: number): string {
  return days === 30 ? "/analytics" : `/analytics?days=${String(days)}`;
}
