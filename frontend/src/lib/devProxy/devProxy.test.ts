import { DEFAULT_PLATFORM_URL, checkDevRequest, devOrigins, type DevRequest } from "@/lib/devProxy";

const PORT = "3000";
const PLATFORM = "http://127.0.0.1:7777/";

function check(request: Partial<DevRequest>) {
  return checkDevRequest({ host: "localhost:3000", origin: null, secFetchSite: null, ...request }, PORT, PLATFORM);
}

describe("devProxy", () => {
  it("lists the dev server's loopback origins", () => {
    expect(devOrigins("3000")).toEqual(["http://localhost:3000", "http://127.0.0.1:3000"]);
    expect(DEFAULT_PLATFORM_URL).toBe("http://127.0.0.1:7777");
  });

  it("allows the console's own requests and forwards the platform's origin", () => {
    expect(check({ secFetchSite: "same-origin" })).toEqual({ allowed: true, origin: null });
    expect(check({ host: "127.0.0.1:3000", secFetchSite: "none" })).toEqual({ allowed: true, origin: null });
    expect(check({ host: "LOCALHOST:3000" })).toEqual({ allowed: true, origin: null });
    expect(check({ origin: "http://localhost:3000", secFetchSite: "same-origin" })).toEqual({
      allowed: true,
      origin: "http://127.0.0.1:7777",
    });
    expect(check({ host: "127.0.0.1:3000", origin: "http://127.0.0.1:3000" })).toEqual({
      allowed: true,
      origin: "http://127.0.0.1:7777",
    });
  });

  it.each([null, "evil.example:3000", "localhost:3001", "localhost", "192.168.1.10:3000", "127.0.0.1.evil.example:3000"])(
    "refuses Host %s (DNS rebinding, LAN, other port)",
    (host) => {
      expect(check({ host })).toEqual({ allowed: false, reason: "Host not allowed" });
    },
  );

  it.each(["http://127.0.0.1:5173", "http://localhost:7777", "https://localhost:3000", "http://evil.example", "null"])(
    "refuses Origin %s",
    (origin) => {
      expect(check({ origin, secFetchSite: "same-origin" })).toEqual({ allowed: false, reason: "Origin not allowed" });
    },
  );

  it.each(["same-site", "cross-site"])("refuses Sec-Fetch-Site %s (e.g. an <img> from another local port)", (site) => {
    expect(check({ secFetchSite: site })).toEqual({ allowed: false, reason: "Cross-site request refused" });
  });
});
