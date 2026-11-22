"use client";

import AddOutlined from "@mui/icons-material/AddOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { PageHeader } from "@/ui-kit";
import { ConfirmDelete } from "@/ui-kit";
import { PromptEditor } from "@/components/PromptEditor";
import { PromptsTable } from "@/components/PromptsTable";
import { api, type PromptOut } from "@/lib/api";

/** The prompt in the panel: an id, a new one, or none (closed). */
type Open = number | "new" | null;

function PromptsPage() {
  const router = useRouter();
  const params = useSearchParams();
  const { data, error } = useQuery({ queryKey: ["prompts"], queryFn: api.prompts });
  // ?id=ID (a link from Agents or Schedules) opens that prompt.
  const fromUrl = Number(params.get("id"));
  const [open, setOpenState] = useState<Open>(Number.isInteger(fromUrl) && fromUrl > 0 ? fromUrl : null);
  const [deleting, setDeleting] = useState<PromptOut | null>(null);

  const setOpen = (next: Open) => {
    setOpenState(next);
    router.replace(typeof next === "number" ? `/prompts?id=${next}` : "/prompts");
  };
  // An id that is not (or no longer) in the list opens nothing.
  const prompt = typeof open === "number" ? data?.find((p) => p.id === open) : undefined;

  return (
    <Stack spacing={2}>
      <PageHeader
        actions={
          <Button variant="contained" startIcon={<AddOutlined />} onClick={() => setOpen("new")}>
            New prompt
          </Button>
        }
      >
        Every agent uses one prompt: it goes before the instructions of every session or schedule the agent runs.
        Editing it changes all of them from their next run.
      </PageHeader>
      {error && <Alert severity="error">{error.message}</Alert>}
      {data && <PromptsTable prompts={data} onEdit={(p) => setOpen(p.id)} onDelete={setDeleting} />}
      {(open === "new" || prompt) && (
        <PromptEditor
          key={prompt?.id ?? "new"}
          prompt={prompt ?? null}
          onSaved={(saved) => {
            if (open === "new") setOpen(saved.id);
          }}
          onClose={() => setOpen(null)}
        />
      )}
      {deleting && (
        <ConfirmDelete
          title={`Delete ${deleting.name}?`}
          text="No agent uses it. This cannot be undone."
          onDelete={async () => {
            await api.deletePrompt(deleting.id);
            if (open === deleting.id) setOpen(null);
          }}
          invalidate={["prompts"]}
          onClose={() => setDeleting(null)}
        />
      )}
    </Stack>
  );
}

export default function Page() {
  return (
    <Suspense>
      <PromptsPage />
    </Suspense>
  );
}
