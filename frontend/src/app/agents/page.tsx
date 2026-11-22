"use client";

import AddOutlined from "@mui/icons-material/AddOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Stack from "@mui/material/Stack";
import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { AgentDialog } from "@/components/AgentDialog";
import { PageHeader } from "@/ui-kit";
import { AgentsTable } from "@/components/AgentsTable";
import { ConfirmDelete } from "@/ui-kit";
import { api, type AgentOut } from "@/lib/api";

function AgentsPage() {
  const router = useRouter();
  const params = useSearchParams();
  const { data, error } = useQuery({
    queryKey: ["agents"],
    queryFn: api.agents,
  });
  // undefined: closed; null: new agent; an agent: edit it.
  const [editing, setEditing] = useState<AgentOut | null | undefined>(
    undefined,
  );
  // ?agent=ID (a link from another page) opens that agent once it is loaded, until you close it.
  const [dismissed, setDismissed] = useState(false);
  const linked = dismissed ? undefined : data?.find((a) => a.id === Number(params.get("agent")));
  const open = editing === undefined ? linked : editing;
  const close = () => {
    setEditing(undefined);
    if (linked) {
      setDismissed(true);
      router.replace("/agents");
    }
  };
  const [deleting, setDeleting] = useState<AgentOut | null>(null);

  return (
    <Stack spacing={2}>
      <PageHeader
        actions={
          <Button
            variant="contained"
            startIcon={<AddOutlined />}
            onClick={() => setEditing(null)}
          >
            New agent
          </Button>
        }
      >
        An agent is a prompt (from Prompts) run by a CLI with a model. Pick it
        when you start a session from Home, or give it a time in Schedules.
      </PageHeader>
      {error && <Alert severity="error">{error.message}</Alert>}
      {data && (
        <AgentsTable agents={data} onEdit={setEditing} onDelete={setDeleting} />
      )}
      {open !== undefined && (
        <AgentDialog key={open?.id ?? "new"} agent={open} onClose={close} />
      )}
      {deleting && (
        <ConfirmDelete
          title={`Delete ${deleting.name}?`}
          text="Its schedules are deleted too. Past sessions stay, and a run in progress is not stopped."
          onDelete={() => api.deleteAgent(deleting.id)}
          invalidate={["agents", "schedules"]}
          onClose={() => setDeleting(null)}
        />
      )}
    </Stack>
  );
}

export default function Page() {
  return (
    <Suspense>
      <AgentsPage />
    </Suspense>
  );
}
