// Development only: the checks the Next dev server runs before proxying /api/* and
// /charles-session to the platform (see src/proxy.ts). The rewrite sets the platform's
// Host on the forwarded request, so the platform's own Host check cannot see a
// DNS-rebinding page (evil.example:3000 resolving to 127.0.0.1) or a LAN client:
// this check must happen here, on the browser's own headers.

/** The dev server's port when `PORT` is unset; `npm run dev` sets `PORT` to it (frontend/package.json). */
export const DEFAULT_DEV_PORT = "6660";

/** Where the dev server proxies the API (`CHARLES_URL`, default the platform's loopback bind). */
export const DEFAULT_PLATFORM_URL = "http://127.0.0.1:7777";

/** Sec-Fetch-Site values of requests made by the console itself or started by the user. */
const ALLOWED_FETCH_SITES = new Set(["same-origin", "none"]);

const LOOPBACK_NAMES = ["localhost", "127.0.0.1"];

export interface DevRequest {
  host: string | null;
  origin: string | null;
  secFetchSite: string | null;
}

export type DevVerdict =
  /** ``origin``: the Origin to forward (the platform's own, so its write check passes), or null for none. */
  | { allowed: true; origin: string | null }
  | { allowed: false; reason: string };

/** The dev server's own origins, as the browser writes them in ``Origin``. */
export function devOrigins(port: string): string[] {
  return LOOPBACK_NAMES.map((name) => `http://${name}:${port}`);
}

/**
 * Allow only requests a browser makes from the dev console itself: ``Host`` is the dev server's
 * loopback address, ``Origin`` (if any) one of its origins, ``Sec-Fetch-Site`` (if any) same-origin
 * or none. A browser cannot forge these headers; a local process can (see the README, "Security").
 */
export function checkDevRequest(request: DevRequest, devPort: string, platformUrl: string): DevVerdict {
  const origins = devOrigins(devPort);
  const hosts = LOOPBACK_NAMES.map((name) => `${name}:${devPort}`);
  if (request.host === null || !hosts.includes(request.host.toLowerCase())) {
    return { allowed: false, reason: "Host not allowed" };
  }
  if (request.origin !== null && !origins.includes(request.origin)) {
    return { allowed: false, reason: "Origin not allowed" };
  }
  if (request.secFetchSite !== null && !ALLOWED_FETCH_SITES.has(request.secFetchSite)) {
    return { allowed: false, reason: "Cross-site request refused" };
  }
  return { allowed: true, origin: request.origin === null ? null : new URL(platformUrl).origin };
}
