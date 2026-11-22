"use client";

import CssBaseline from "@mui/material/CssBaseline";
import { ThemeProvider } from "@mui/material/styles";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import { theme } from "@/lib/theme";

export function Providers({ children }: { children: ReactNode }) {
  // Polling is cheap: every query hits the local SQLite only, never an LLM.
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { refetchInterval: 5000, retry: 1, staleTime: 2000 } } }),
  );
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    </ThemeProvider>
  );
}
