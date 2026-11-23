/**
 * The app's toast: a short notice of how a write ended, shown by ``ui-kit/Toaster``. One at a time, and the newest
 * replaces the one on screen: what you just did matters more than an older notice still fading out.
 *
 * A module store, not a React context: the query client's mutation cache (built outside React) raises them too.
 */

export type ToastSeverity = "success" | "error";

export interface Toast {
  id: number;
  severity: ToastSeverity;
  text: string;
}

type Listener = () => void;

let shown: Toast | null = null;
let nextId = 1;
const listeners = new Set<Listener>();

function emit(): void {
  for (const listener of listeners) listener();
}

function push(severity: ToastSeverity, text: string): void {
  shown = { id: nextId++, severity, text };
  emit();
}

/** The text of whatever was thrown: an ``Error``'s message, else the value as a string. */
export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

export const toast = {
  success: (text: string) => push("success", text),
  error: (error: unknown) => push("error", errorText(error)),
};

/** The toast on screen, or null. */
export function currentToast(): Toast | null {
  return shown;
}

/** Hide a toast once it has been seen or closed; a newer one that replaced it stays. */
export function dismissToast(id: number): void {
  if (shown?.id !== id) return;
  shown = null;
  emit();
}

export function subscribeToasts(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Hide whatever is shown (tests start each case clean). */
export function clearToasts(): void {
  shown = null;
  emit();
}
