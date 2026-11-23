import { vi } from "vitest";

import type { PromptOut, RevisionOut } from "@/lib/api";
import { requestBody, requestUrl } from "./fetch";

export const REVIEW: PromptOut = { id: 1, name: "Review", body: "You review MRs", used_by: ["Reviewer"], included_by: [], use_for: null, version: 3, created_at: "", updated_at: "" };
export const SPARE: PromptOut = { id: 2, name: "Spare", body: "Unused", used_by: [], included_by: [], use_for: null, version: 1, created_at: "", updated_at: "" };

export const REVISIONS: RevisionOut[] = [
  { version: 3, name: "Review", body: "## Current text", reason: null, created_at: "2026-11-17T12:00:00Z" },
  { version: 2, name: "Review", body: "## Older text", reason: "Restored version 1", created_at: "2026-11-16T12:00:00Z" },
  { version: 1, name: "Review", body: "## First text", reason: null, created_at: "2026-11-15T12:00:00Z" },
];

interface Sent { method: string; url: string; body: unknown }

export function mockPromptsApi(initial: PromptOut[] = [REVIEW, SPARE], status = 200) {
  let prompts = initial;
  const sent: Sent[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = requestUrl(input);
    const method = init?.method ?? "GET";
    if (method === "GET" && url === "/api/providers/item-kinds")
      return new Response(JSON.stringify([{ key: "checks_failed", label: "Checks failing", session_label: "Fix pipeline" }]), { status: 200 });
    if (method === "GET") return new Response(JSON.stringify(url.endsWith("/revisions") ? REVISIONS : prompts), { status: 200 });
    const body = requestBody(init) ?? null;
    sent.push({ method, url, body });
    if (status >= 400) return new Response(JSON.stringify({ detail: "Already exists" }), { status });
    if (method === "DELETE") return new Response(null, { status: 204 });
    const saved = url.endsWith("/restore")
      ? { ...REVIEW, name: REVISIONS[1]!.name, body: REVISIONS[1]!.body, version: 4 }
      : { ...REVIEW, id: method === "POST" ? 9 : REVIEW.id, used_by: [], included_by: [], ...body, version: REVIEW.version + 1 };
    if (method === "POST") prompts = [...prompts, saved]; // the next list has it, as on the server
    return new Response(JSON.stringify(saved), { status });
  });
  return sent;
}
