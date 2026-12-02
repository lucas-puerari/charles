// @vitest-environment node
import { NextRequest } from "next/server";

import { proxy } from "./proxy";

const request = (headers: Record<string, string>) => new NextRequest("http://localhost:6660/api/inbox", { headers });
/** The Origin the proxied request carries to the platform, or null when it is left as the browser sent it. */
const forwardedOrigin = (response: Response) => response.headers.get("x-middleware-request-origin");

beforeEach(() => {
  vi.stubEnv("PORT", undefined);
  vi.stubEnv("CHARLES_URL", undefined);
});

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("dev proxy", () => {
  it("refuses a request from another host with a 403 the console can read", async () => {
    const response = proxy(request({ host: "evil.example:6660" }));
    expect(response.status).toBe(403);
    expect(await response.json()).toEqual({ detail: "Host not allowed", code: "FORBIDDEN" });
    expect(response.headers.get("x-middleware-next")).toBeNull();
  });

  it("forwards the default platform's origin in place of the dev server's on port 6660", () => {
    const response = proxy(request({ host: "localhost:6660", origin: "http://localhost:6660", "sec-fetch-site": "same-origin" }));
    expect(response.headers.get("x-middleware-next")).toBe("1");
    expect(forwardedOrigin(response)).toBe("http://127.0.0.1:7777");
  });

  it("follows PORT and CHARLES_URL", () => {
    vi.stubEnv("PORT", "4000");
    vi.stubEnv("CHARLES_URL", "http://127.0.0.1:9999/base");
    expect(proxy(request({ host: "localhost:6660" })).status).toBe(403);
    const response = proxy(request({ host: "localhost:4000", origin: "http://localhost:4000" }));
    expect(forwardedOrigin(response)).toBe("http://127.0.0.1:9999");
  });

  it("forwards a request without Origin without adding one", () => {
    const response = proxy(request({ host: "127.0.0.1:6660" }));
    expect(response.headers.get("x-middleware-next")).toBe("1");
    expect(forwardedOrigin(response)).toBeNull();
  });
});
