import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";

import { makeQueryClient } from "@/lib/queryClient";
import { Toaster } from "@/ui-kit/Toaster";

/** The app's query client (its toasts on every write) that does not retry failed queries. */
export const testClient = () => makeQueryClient({ queries: { retry: false } });

/** `node` as the app renders it: inside `client` (a fresh test client by default), with the toasts. */
export function inApp(node: ReactNode, client = testClient()) {
  return (
    <QueryClientProvider client={client}>
      {node}
      <Toaster />
    </QueryClientProvider>
  );
}

/** Renders `node` as the app does: its query client and toasts. */
export function wrap(node: ReactNode, client = testClient()) {
  return render(inApp(node, client));
}

/** Types `value` into the field labelled `label`. */
export const typeIn = (label: RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
