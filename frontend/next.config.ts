import type { NextConfig } from "next";

import { DEFAULT_PLATFORM_URL } from "./src/lib/devProxy";

const PLATFORM = process.env.CHARLES_URL ?? DEFAULT_PLATFORM_URL;

// Production: static export served by `charles serve` (same origin, no proxy needed).
// Development (`npm run dev`): proxy the API to the running platform. The platform's
// session cookie is obtained through /charles-session, which proxies a dedicated
// platform endpoint so its Set-Cookie lands on the dev origin even without a built UI.
// src/proxy.ts checks Host/Origin before these rewrites (DNS rebinding, other local origins).
const nextConfig: NextConfig =
  process.env.NODE_ENV === "production"
    ? { output: "export", images: { unoptimized: true } }
    : {
        rewrites: () =>
          Promise.resolve([
            { source: "/api/:path*", destination: `${PLATFORM}/api/:path*` },
            { source: "/charles-session", destination: `${PLATFORM}/charles-session` },
          ]),
      };

export default nextConfig;
