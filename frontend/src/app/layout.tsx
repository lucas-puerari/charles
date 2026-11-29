import InitColorSchemeScript from "@mui/material/InitColorSchemeScript";
import { AppRouterCacheProvider } from "@mui/material-nextjs/v16-appRouter";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import type { Metadata } from "next";
import type { ReactNode } from "react";

import { Providers } from "@/components/Providers";
import { EditorProvider } from "@/components/LocalPath";
import { Shell } from "@/components/Shell";
import { COLOR_SCHEME_ATTRIBUTE } from "@/lib/theme/colorScheme";
import { INIT_THEME_PRESET_SCRIPT } from "@/lib/theme/themePresets";

export const metadata: Metadata = {
  title: "Charles",
  description: "Coordinate AI coding agents from one place",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <body>
        {/* Apply both appearance choices before the first paint. */}
        <InitColorSchemeScript attribute={COLOR_SCHEME_ATTRIBUTE} />
        <script dangerouslySetInnerHTML={{ __html: INIT_THEME_PRESET_SCRIPT }} />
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
