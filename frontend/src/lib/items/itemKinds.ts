// The kinds of inbox items the providers report, as the backend catalog names them.

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

/** The label of an item kind ("Checks failing"); its key while the list loads or for a kind no provider reports. */
export function useItemKindLabel(): (key: string) => string {
  const kinds = useQuery({ queryKey: ["item-kinds"], queryFn: api.itemKinds, staleTime: Infinity });
  const labels = new Map((kinds.data ?? []).map((k) => [k.key, k.label]));
  return (key) => labels.get(key) ?? key;
}
