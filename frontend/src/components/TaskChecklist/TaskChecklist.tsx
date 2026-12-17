"use client";

import CancelOutlined from "@mui/icons-material/CancelOutlined";
import CheckCircle from "@mui/icons-material/CheckCircle";
import ChecklistOutlined from "@mui/icons-material/ChecklistOutlined";
import PlayCircleOutline from "@mui/icons-material/PlayCircleOutlineOutlined";
import RadioButtonUnchecked from "@mui/icons-material/RadioButtonUnchecked";
import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

import type { Todo, TodoStatus } from "@/lib/todos";

const STATUS: Record<TodoStatus, { label: string; icon: ReactNode }> = {
  pending: { label: "To do", icon: <RadioButtonUnchecked sx={{ fontSize: 16, color: "text.disabled" }} /> },
  in_progress: { label: "In progress", icon: <PlayCircleOutline sx={{ fontSize: 16, color: "info.main" }} /> },
  completed: { label: "Done", icon: <CheckCircle sx={{ fontSize: 16, color: "success.main" }} /> },
  cancelled: { label: "Cancelled", icon: <CancelOutlined sx={{ fontSize: 16, color: "text.disabled" }} /> },
};

/**
 * The agent's task list, folded to one line ("Tasks 3 of 7 done", and the task in progress) and opened on request.
 * Nothing when the list is empty.
 */
export function TaskChecklist({ todos }: { todos: Todo[] }) {
  if (todos.length === 0) return null;
  const done = todos.filter((t) => t.status === "completed").length;
  const current = todos.find((t) => t.status === "in_progress");
  return (
    <Box
      component="details"
      role="group"
      aria-label="Tasks"
      sx={{
        "& > summary": { cursor: "pointer", listStyle: "none" },
        "& > summary::-webkit-details-marker": { display: "none" },
      }}
    >
      <Stack
        component="summary"
        direction="row"
        spacing={0.75}
        sx={{ alignItems: "center", minWidth: 0 }}>
        <ChecklistOutlined sx={{ fontSize: 18, color: "text.secondary" }} />
        <Typography
          variant="caption"
          sx={{ fontWeight: 700, flexShrink: 0 }}>
          {`Tasks ${done} of ${todos.length} done`}
        </Typography>
        {current && (
          <Typography
            variant="caption"
            noWrap
            sx={{ color: "text.secondary", minWidth: 0 }}>
            {`· ${current.text}`}
          </Typography>
        )}
      </Stack>
      <Stack component="ul" spacing={0.25} sx={{ m: 0, mt: 0.75, p: 0, listStyle: "none", maxHeight: 220, overflow: "auto" }}>
        {todos.map((t) => (
          <Stack component="li" key={t.id} direction="row" spacing={0.75} sx={{ alignItems: "flex-start" }}>
            <Box component="span" role="img" aria-label={STATUS[t.status].label} sx={{ display: "flex", pt: "2px" }}>
              {STATUS[t.status].icon}
            </Box>
            <Typography
              variant="body2"
              color={t.status === "completed" || t.status === "cancelled" ? "text.secondary" : "text.primary"}
              sx={{ textDecoration: t.status === "cancelled" ? "line-through" : undefined }}
            >
              {t.text}
            </Typography>
          </Stack>
        ))}
      </Stack>
    </Box>
  );
}
