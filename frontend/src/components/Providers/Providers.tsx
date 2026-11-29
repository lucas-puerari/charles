"use client";

import CssBaseline from "@mui/material/CssBaseline";
import GlobalStyles from "@mui/material/GlobalStyles";
import { ThemeProvider } from "@mui/material/styles";
import { QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { makeQueryClient } from "@/lib/queryClient";
import { presetStyles, theme } from "@/lib/theme";
import { Toaster } from "@/ui-kit";

export function Providers({ children }: { children: ReactNode }) {
  // Polling is cheap: every query hits the local SQLite only, never an LLM.
  const [client] = useState(
    () => makeQueryClient({ queries: { refetchInterval: 5000, retry: 1, staleTime: 2000 } }),
  );
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <GlobalStyles styles={presetStyles} />
      <QueryClientProvider client={client}>
        {children}
        <Toaster />
      </QueryClientProvider>
    </ThemeProvider>
  );
}
