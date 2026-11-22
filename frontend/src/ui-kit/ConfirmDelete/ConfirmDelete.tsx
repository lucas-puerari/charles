"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { ConfirmDialog } from "../ConfirmDialog";

/** Confirm, delete, refresh ``invalidate`` queries, close. */
export function ConfirmDelete({
  title,
  text,
  onDelete,
  invalidate,
  onClose,
}: {
  title: string;
  text: string;
  onDelete: () => Promise<unknown>;
  invalidate: string[];
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: onDelete,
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
      error={remove.error}
      onConfirm={() => remove.mutate()}
      onClose={onClose}
    >
      {text}
    </ConfirmDialog>
  );
}
