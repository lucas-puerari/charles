import { runInNewContext } from "node:vm";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";

import { THEME_PRESET_ATTRIBUTE, THEME_PRESET_STORAGE_KEY } from "@/lib/theme/themePresets";

import RootLayout, { metadata } from "./layout";

vi.mock("geist/font/sans", () => ({ GeistSans: { variable: "font-sans-var" } }));
vi.mock("geist/font/mono", () => ({ GeistMono: { variable: "font-mono-var" } }));
vi.mock("@/components/Shell", () => ({ Shell: ({ children }: { children: ReactNode }) => <main>{children}</main> }));

describe("RootLayout", () => {
  it("names the console in the browser tab", () => {
    expect(metadata).toEqual({ title: "Charles", description: "Coordinate AI coding agents from one place" });
  });

  it("renders the page inside the shell, with both fonts and the saved color scheme applied before paint", () => {
    const html = renderToStaticMarkup(
      <RootLayout>
        <p>Home page</p>
      </RootLayout>,
    );
    const doc = new DOMParser().parseFromString(html, "text/html");
    expect(doc.documentElement.lang).toBe("en");
    expect(doc.documentElement.className).toBe("font-sans-var font-mono-var");
    expect(doc.querySelector("body main p")?.textContent).toBe("Home page");
    // InitColorSchemeScript sets the saved mode on <html> through this attribute.
    expect(doc.querySelector("body script")?.textContent).toContain("data-mui-color-scheme");
  });

  it.each(["ember", "unknown", null])("applies only valid saved palettes before the app renders (%s)", (saved) => {
    const doc = new DOMParser().parseFromString(renderToStaticMarkup(<RootLayout>Home</RootLayout>), "text/html");
    const script = Array.from(doc.querySelectorAll("body script"))
      .find((node) => node.textContent.includes(THEME_PRESET_ATTRIBUTE));
    expect(script?.nextElementSibling).not.toBeNull();
    const getItem = vi.fn(() => saved);
    runInNewContext(script!.textContent, { document: doc, localStorage: { getItem } });
    expect(getItem).toHaveBeenCalledWith(THEME_PRESET_STORAGE_KEY);
    expect(doc.documentElement.getAttribute(THEME_PRESET_ATTRIBUTE)).toBe(saved === "ember" ? saved : null);
  });
});
