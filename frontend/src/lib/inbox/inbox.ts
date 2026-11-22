// Inbox triage helpers: filters, snooze presets and per-viewer storage.

import type { ItemOut } from "@/lib/api";
import { sourceLabel } from "@/lib/items";

export interface InboxFilter {
  project: string;
  source: string;
  q: string;
}

export const NO_FILTER: InboxFilter = { project: "", source: "", q: "" };

export function isFiltered(f: InboxFilter): boolean {
  return Boolean(f.project || f.source || f.q.trim());
}

/** Does the item pass the filter? Search looks at title, reference, project, author and page. */
export function matches(item: ItemOut, f: InboxFilter): boolean {
  if (f.project && item.project !== f.project) return false;
  if (f.source && sourceLabel(item) !== f.source) return false;
  const q = f.q.trim().toLowerCase();
  if (!q) return true;
  const fields = [item.title, item.project, item.payload.ref, item.payload.author, item.payload.page];
  return fields.some((v) => typeof v === "string" && v.toLowerCase().includes(q));
}

/** Projects and sources present in the inbox, for the filter menus. */
export function filterOptions(items: ItemOut[]): { projects: string[]; sources: string[] } {
  const projects = new Set<string>();
  const sources = new Set<string>();
  for (const i of items) {
    if (i.project) projects.add(i.project);
    sources.add(sourceLabel(i));
  }
  return { projects: [...projects].sort(), sources: [...sources].sort() };
}

export interface SnoozePreset {
  label: string;
  until: Date;
}

function at(day: Date, hours: number): Date {
  const d = new Date(day);
  d.setHours(hours, 0, 0, 0);
  return d;
}

/** Snooze choices in local time: 1 hour, 3 hours, this evening (before 17:00), tomorrow 9:00, next Monday 9:00. */
export function snoozePresets(now: Date = new Date()): SnoozePreset[] {
  const presets: SnoozePreset[] = [
    { label: "1 hour", until: new Date(now.getTime() + 3600_000) },
    { label: "3 hours", until: new Date(now.getTime() + 3 * 3600_000) },
  ];
  if (now.getHours() < 17) presets.push({ label: "This evening", until: at(now, 18) });
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  presets.push({ label: "Tomorrow 9:00", until: at(tomorrow, 9) });
  const monday = new Date(now);
  monday.setDate(now.getDate() + (((8 - now.getDay()) % 7) || 7));
  presets.push({ label: "Monday 9:00", until: at(monday, 9) });
  return presets;
}

/** Per-viewer convenience storage: never required, so every failure falls back quietly. */
export function loadJson<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? { ...fallback, ...(JSON.parse(raw) as T) } : fallback;
  } catch {
    return fallback;
  }
}

export function saveJson(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // private mode or storage blocked: the preference just is not remembered
  }
}
