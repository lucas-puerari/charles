import { vi } from "vitest";

export interface Call { url: string; method: string; body: unknown }

/** The URL a fetch was called with, whatever form the caller passed it in. */
export function requestUrl(input: RequestInfo | URL): string {
  if (typeof input === "string") return input;
  return input instanceof URL ? input.href : input.url;
}

/** The parsed JSON body of a fetch, or undefined when it sent none. */
export function requestBody(init?: RequestInit): unknown {
  return typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined;
}

/** Stubs global fetch with `handler`; a non-Response result is sent as a 200 JSON body. Returns the calls seen. */
export function mockFetch(handler: (url: string, init?: RequestInit) => unknown = () => ({})) {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = requestUrl(input);
    calls.push({ url, method: init?.method ?? "GET", body: requestBody(init) });
    const out = handler(url, init);
    return out instanceof Response ? out : new Response(JSON.stringify(out ?? {}), { status: 200 });
  });
  return calls;
}
