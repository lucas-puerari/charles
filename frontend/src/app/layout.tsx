import InitColorSchemeScript from "@mui/material/InitColorSchemeScript";
import { AppRouterCacheProvider } from "@mui/material-nextjs/v16-appRouter";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import type { Metadata } from "next";
import type { ReactNode } from "react";

import { Providers } from "@/components/Providers";
import { EditorProvider } from "@/components/LocalPath";
import { Shell } from "@/components/Shell";
import { COLOR_SCHEME_ATTRIBUTE } from "@/lib/theme";

export const metadata: Metadata = {
  title: "Charles",
  description: "Coordinate AI coding agents from one place",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <body>
        {/* Applies the saved light/dark choice before the first paint, so the page does not flash. */}
        <InitColorSchemeScript attribute={COLOR_SCHEME_ATTRIBUTE} />
        <AppRouterCacheProvider>
          <Providers>
            <EditorProvider>
              <Shell>{children}</Shell>
            </EditorProvider>
          </Providers>
        </AppRouterCacheProvider>
      </body>
    </html>
  );
}
