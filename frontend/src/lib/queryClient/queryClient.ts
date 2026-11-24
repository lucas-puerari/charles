import { MutationCache, QueryClient, type DefaultOptions } from "@tanstack/react-query";

import { toast } from "../toast";

/**
 * What a mutation says about itself to the app-wide toasts (``meta`` of ``useMutation``). It extends ``Record``:
 * React Query only takes a registered meta that is assignable to ``Record<string, unknown>``.
 */
export interface MutationToasts extends Record<string, unknown> {
  /**
   * The success toast: a text, or one built from what the write returned and was sent (``null``: none, e.g. when
   * the answer itself reports a failure). None when absent.
   */
  success?: string | ((data: unknown, variables: unknown) => string | null);
}

declare module "@tanstack/react-query" {
  interface Register {
    mutationMeta: MutationToasts;
  }
}

/**
 * The query client of the app and of its tests: every failed write shows its error as a toast, and a write whose
 * ``meta.success`` is set shows that once it succeeds. Raised from the cache, so a toast still shows when the
 * component that started the write is gone.
 */
export function makeQueryClient(defaultOptions?: DefaultOptions): QueryClient {
  return new QueryClient({
    defaultOptions,
    mutationCache: new MutationCache({
      onError: (error) => toast.error(error),
      onSuccess: (data, variables, _context, mutation) => {
        const success = mutation.meta?.success;
        const text = typeof success === "function" ? success(data, variables) : success;
        if (text) toast.success(text);
      },
    }),
  });
}
