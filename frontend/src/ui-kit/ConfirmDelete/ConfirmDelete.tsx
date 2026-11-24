"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { ConfirmDialog } from "../ConfirmDialog";

/** Confirm, delete, refresh ``invalidate`` queries, close; ``done`` is the success toast. */
export function ConfirmDelete({
  title,
  text,
  onDelete,
  invalidate,
  done = "Deleted",
  onClose,
}: {
  title: string;
  text: string;
  onDelete: () => Promise<unknown>;
  invalidate: string[];
  done?: string;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: onDelete,
    meta: { success: done },
    onSuccess: () => {
      for (const key of invalidate) void queryClient.invalidateQueries({ queryKey: [key] });
      onClose();
    },
  });
  return (
    <ConfirmDialog
      title={title}
      confirmLabel="Delete"
      color="error"
      busy={remove.isPending}
      onConfirm={() => remove.mutate()}
      onClose={onClose}
    >
      {text}
    </ConfirmDialog>
  );
}
