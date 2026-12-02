import { NextResponse, type NextRequest } from "next/server";

import { DEFAULT_DEV_PORT, DEFAULT_PLATFORM_URL, checkDevRequest } from "@/lib/devProxy";

// Development only (`npm run dev`): guards the rewrites in next.config.ts. The production
// build is a static export, where Next does not run this file at all.
export function proxy(request: NextRequest): NextResponse {
  const verdict = checkDevRequest(
    {
      host: request.headers.get("host"),
      origin: request.headers.get("origin"),
      secFetchSite: request.headers.get("sec-fetch-site"),
    },
    process.env.PORT ?? DEFAULT_DEV_PORT,
    process.env.CHARLES_URL ?? DEFAULT_PLATFORM_URL,
  );
  if (!verdict.allowed) {
    return NextResponse.json({ detail: verdict.reason, code: "FORBIDDEN" }, { status: 403 });
  }
  // The browser's Origin is the dev server's, which the platform refuses on writes. It has just
  // been checked, so forward the platform's own origin instead.
  const headers = new Headers(request.headers);
  if (verdict.origin !== null) headers.set("origin", verdict.origin);
  return NextResponse.next({ request: { headers } });
}

export const config = { matcher: ["/api/:path*", "/charles-session"] };
