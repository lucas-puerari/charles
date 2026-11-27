import type { ConversationEntry } from "@/lib/api";
import { lineDiff, patchLines, type DiffLine } from "@/lib/diff";

export type Fields = Record<string, unknown>;

/** A tool call's input as an object; null when it is not one (a truncated input is no longer valid JSON). */
export function inputOf(text: string): Fields | null {
  try {
    const input: unknown = JSON.parse(text);
    return input && typeof input === "object" && !Array.isArray(input) ? (input as Fields) : null;
  } catch {
    return null;
  }
}

/** The first of ``keys`` holding a string: each CLI names the same field its own way. */
export function str(fields: Fields, ...keys: string[]): string | null {
  for (const key of keys) {
    const value = fields[key];
    if (typeof value === "string") return value;
  }
  return null;
}

/**
 * What a call does to a file, when it edits or writes one:
 * - ``edit``: the replaced text as a line diff, one part per replacement (pi and MultiEdit send several);
 * - ``write``: the whole new content (the call does not carry what the file held before);
 * - ``patch``: a patch's own lines (opencode's and codex's ``apply_patch``).
 */
export type FileChange =
  | { kind: "edit"; path: string | null; lines: DiffLine[] }
  | { kind: "write"; path: string | null; content: string }
  | { kind: "patch"; path: null; lines: DiffLine[] };

/** How a patch in codex's own format starts (codex sends ``apply_patch`` the patch as it is, not as JSON). */
const PATCH_START = "*** Begin Patch";

/**
 * The file change of a tool call, or null for any other call.
 * Claude: ``Edit {file_path, old_string, new_string}``, ``MultiEdit {file_path, edits}``, ``Write {file_path, content}``;
 * opencode: ``edit {filePath, oldString, newString}``, ``write {filePath, content}``, ``apply_patch {patchText}``;
 * pi: ``edit {path, edits: [{oldText, newText}]}``, ``write {path, content}``;
 * codex: ``apply_patch`` with the patch itself as input (``{input}`` in older versions).
 */
export function fileChangeOf(entry: Pick<ConversationEntry, "tool" | "text">): FileChange | null {
  const tool = entry.tool?.toLowerCase();
  if (!tool) return null;
  if (tool === "apply_patch" && entry.text.startsWith(PATCH_START)) {
    return { kind: "patch", path: null, lines: patchLines(entry.text) };
  }
  const input = inputOf(entry.text);
  if (!input) return null;
  const path = str(input, "file_path", "filePath", "path");
  if (tool === "write") {
    const content = str(input, "content");
    return content === null ? null : { kind: "write", path, content };
  }
  if (tool === "apply_patch" || tool === "patch") {
    const patch = str(input, "patchText", "patch", "input");
    return patch === null ? null : { kind: "patch", path: null, lines: patchLines(patch) };
  }
  if (tool !== "edit" && tool !== "multiedit") return null;
  const parts = Array.isArray(input.edits) ? input.edits : [input];
  const hunks = parts.flatMap((part): DiffLine[][] => {
    if (!part || typeof part !== "object") return [];
    const fields = part as Fields;
    const before = str(fields, "old_string", "oldString", "oldText");
    const after = str(fields, "new_string", "newString", "newText");
    return before === null || after === null ? [] : [lineDiff(before, after)];
  });
  if (hunks.length === 0) return null;
  return {
    kind: "edit",
    path,
    lines: hunks.flatMap((h, i) => (i === 0 ? h : [{ kind: "hunk", text: "⋯" } satisfies DiffLine, ...h])),
  };
}
