import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";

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
});
