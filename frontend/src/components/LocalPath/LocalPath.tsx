"use client";

import Link from "@mui/material/Link";
import Tooltip from "@mui/material/Tooltip";
import { useMutation, useQuery } from "@tanstack/react-query";
import { createContext, useContext, useMemo, type ReactNode, type SyntheticEvent } from "react";

import { api } from "@/lib/api";

export const EDITOR_KEY = ["editor"] as const;

/** What a local path needs to open: the editor's name, and how to open a path in it. */
interface Editor {
  name: string;
  open: (path: string) => void;
}

/** ``null``: no editor ready (none picked, not installed, or outside the app), so paths stay plain text. */
const EditorContext = createContext<Editor | null>(null);

/** Reads the editor picked in Settings, System once for the whole app, for every ``LocalPath`` in it. */
export function EditorProvider({ children }: { children: ReactNode }) {
  const { data } = useQuery({ queryKey: EDITOR_KEY, queryFn: api.editor, staleTime: 60_000 });
  const { mutate } = useMutation({ mutationFn: api.openInEditor });
  const name = data?.ready ? data.editors.find((e) => e.key === data.selected)?.name : undefined;
  const editor = useMemo(() => (name ? { name, open: (path: string) => mutate(path) } : null), [name, mutate]);
  return <EditorContext.Provider value={editor}>{children}</EditorContext.Provider>;
}

/** Keeps a click or a key on the link from also opening the row or card it sits in. */
const stop = (e: SyntheticEvent) => e.stopPropagation();

/**
 * A local folder or file as the console shows it (``children``: its short name): a link that opens ``path`` in the
 * editor picked in Settings, System. No editor ready, or no path: the plain text, as before.
 */
export function LocalPath({ path, children }: { path: string | null | undefined; children: ReactNode }) {
  const editor = useContext(EditorContext);
  if (!path || !editor) return <>{children}</>;
  const label = `Open in ${editor.name}: ${path}`;
  return (
    <Tooltip title={label}>
      <Link
        component="button"
        type="button"
        color="inherit"
        underline="hover"
        aria-label={label}
        onKeyDown={stop}
        onClick={(e: SyntheticEvent) => {
          stop(e);
          editor.open(path);
        }}
        sx={{ font: "inherit", verticalAlign: "baseline", textAlign: "left", maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis" }}
      >
        {children}
      </Link>
    </Tooltip>
  );
}
