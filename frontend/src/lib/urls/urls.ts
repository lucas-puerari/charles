// Links into the console that carry state in the query string, so they can be shared and survive a reload.

/** ``/sessions``, with ``session`` when its conversation is open. */
export function sessionsUrl(sessionId: number | null): string {
  return sessionId ? `/sessions?session=${sessionId}` : "/sessions";
}
