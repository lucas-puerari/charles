"use client";

import ArticleOutlined from "@mui/icons-material/ArticleOutlined";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import { skipToken, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ConfirmDialog, FormPanel, MarkdownView } from "@/ui-kit";
import { api, PROMPT_MAX, type PromptIn, type PromptOut } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import { PROMPT_FIELDS } from "@/lib/items";

/** Visible lines of the prompt box on a short screen: it scrolls inside instead of growing with the text. */
export const EDITOR_ROWS = 22;
/**
 * The box takes the panel's height: the window minus the panel header and footer and the fields around
 * it (about 430px), never less than the 22 rows. Edit and Preview have the same height.
 */
const EDITOR_HEIGHT = `max(${EDITOR_ROWS * 20 + 34}px, calc(100dvh - 430px))`;

const EMPTY: PromptIn = { name: "", body: "", use_for: null };
const NO_KIND = "";

/** True when the keyboard event is Cmd+S (macOS) or Ctrl+S. */
export function isSaveShortcut(e: { key: string; metaKey: boolean; ctrlKey: boolean }): boolean {
  return e.key.toLowerCase() === "s" && (e.metaKey || e.ctrlKey);
}

/**
 * Create (``prompt`` null) or edit a prompt in the side panel. The form is seeded once: polling does not
 * overwrite what you are typing. Cmd/Ctrl+S saves and keeps the panel open; closing with unsaved changes
 * asks first, and so does leaving the page.
 */
export function PromptEditor({
  prompt,
  onSaved,
  onClose,
}: {
  prompt: PromptOut | null;
  onSaved: (saved: PromptOut) => void;
  onClose: () => void;
}) {
  // What was last loaded or saved: Save stays off until the form differs from it.
  const [base, setBase] = useState<PromptIn>(prompt ? { name: prompt.name, body: prompt.body, use_for: prompt.use_for } : EMPTY);
  const [form, setForm] = useState<PromptIn>(base);
  const [mode, setMode] = useState<"edit" | "preview" | "history">("edit");
  const [version, setVersion] = useState(prompt?.version ?? 0);
  const [selectedVersion, setSelectedVersion] = useState<number | null>(null);
  const [restoring, setRestoring] = useState<{ id: number; version: number } | null>(null);
  const queryClient = useQueryClient();
  const kinds = useQuery({ queryKey: ["item-kinds"], queryFn: api.itemKinds, staleTime: Infinity });
  const revisionsKey = ["prompts", prompt?.id, "revisions"];
  const revisions = useQuery({
    queryKey: revisionsKey,
    queryFn: prompt && mode === "history" ? () => api.promptRevisions(prompt.id) : skipToken,
  });
  const selected = revisions.data?.find((r) => r.version === selectedVersion) ?? revisions.data?.[0];
  const dirty = form.name !== base.name || form.body !== base.body || (form.use_for ?? null) !== (base.use_for ?? null);
  const tooLong = form.body.length > PROMPT_MAX;
  const valid = form.name.trim() !== "" && form.body.trim() !== "" && !tooLong;

  const updateSaved = (saved: PromptOut) => {
    queryClient.setQueryData<PromptOut[]>(["prompts"], (list = []) =>
      [...list.filter((p) => p.id !== saved.id), saved].sort((a, b) => a.name.localeCompare(b.name)),
    );
    void queryClient.invalidateQueries({ queryKey: ["prompts"] });
    void queryClient.invalidateQueries({ queryKey: ["agents"] });
    setVersion(saved.version);
    setBase({ name: saved.name, body: saved.body, use_for: saved.use_for });
    setForm({ name: saved.name, body: saved.body, use_for: saved.use_for });
    // Taking a kind moves it from the prompt that had it: the list shows both changes.
    onSaved(saved);
  };

  const save = useMutation({
    mutationFn: (body: PromptIn) => (prompt ? api.updatePrompt(prompt.id, body) : api.createPrompt(body)),
    meta: { success: prompt ? "Prompt saved" : "Prompt created" },
    onSuccess: (saved) => {
      updateSaved(saved);
      if (prompt) void queryClient.invalidateQueries({ queryKey: revisionsKey });
    },
  });
  const restore = useMutation({
    mutationFn: ({ id, version: revision }: { id: number; version: number }) => api.restorePrompt(id, revision),
    meta: { success: (_data, v) => `Version ${(v as { version: number }).version} restored` },
    onSuccess: (saved) => {
      updateSaved(saved);
      setSelectedVersion(null);
      setRestoring(null);
      void queryClient.invalidateQueries({ queryKey: revisionsKey });
    },
  });
  const canSave = dirty && valid && !save.isPending;

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (!isSaveShortcut(e)) return;
    e.preventDefault();
    if (canSave) save.mutate(form);
  };

  return (
    <>
      <FormPanel
        overline={prompt ? `Prompt · v${version}` : "Prompt"}
        icon={<ArticleOutlined fontSize="small" />}
        title={prompt ? prompt.name : "New prompt"}
        onClose={onClose}
        onSubmit={() => save.mutate(form)}
        canSubmit={valid}
        submitting={save.isPending}
        dirty={dirty}
      >
        <Stack spacing={2} onKeyDown={onKeyDown}>
          <TextField
            label="Name"
            value={form.name}
            onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            required
            slotProps={{ htmlInput: { maxLength: 100 } }}
          />
          <TextField
            select
            label="Start sessions for"
            value={form.use_for ?? NO_KIND}
            onChange={(e) => setForm((f) => ({ ...f, use_for: e.target.value || null }))}
            helperText={
              form.use_for
                ? `Start session on this kind of item begins from this prompt. Placeholders: ${PROMPT_FIELDS.map((f) => `{{${f}}}`).join(", ")}`
                : "Optional: the kind of inbox item whose sessions begin from this prompt"
            }
          >
            <MenuItem value={NO_KIND}>No item kind</MenuItem>
            {(kinds.data ?? []).map((k) => (
              <MenuItem key={k.key} value={k.key}>
                {k.label}
              </MenuItem>
            ))}
            {/* A kind no provider reports anymore stays selectable, so saving does not drop it. */}
            {form.use_for && kinds.data && !kinds.data.some((k) => k.key === form.use_for) && (
              <MenuItem value={form.use_for}>{form.use_for}</MenuItem>
            )}
          </TextField>
          <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
            <ToggleButtonGroup
              size="small"
              exclusive
              value={mode}
              onChange={(_e, value: "edit" | "preview" | "history" | null) => value && setMode(value)}
              aria-label="View"
            >
              <ToggleButton value="edit">Edit</ToggleButton>
              <ToggleButton value="preview">Preview</ToggleButton>
              {prompt && <ToggleButton value="history">History</ToggleButton>}
            </ToggleButtonGroup>
            {dirty && (
              <Typography variant="caption" sx={{ color: "warning.main" }}>
                Unsaved changes
              </Typography>
            )}
            <Typography
              variant="caption"
              sx={{ color: "text.secondary", ml: "auto" }}>
              ⌘S / Ctrl+S saves
            </Typography>
          </Stack>
          {mode === "edit" ? (
            <TextField
              label="Prompt"
              value={form.body}
              onChange={(e) => setForm((f) => ({ ...f, body: e.target.value }))}
              required
              multiline
              rows={EDITOR_ROWS}
              error={tooLong}
              sx={{
                "& .MuiInputBase-root": { height: EDITOR_HEIGHT, alignItems: "flex-start" },
                "& textarea": { height: "100% !important", overflow: "auto !important" },
              }}
              slotProps={{
                htmlInput: {
                  spellCheck: false,
                  style: { fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: 13, lineHeight: "20px" },
                },
              }}
            />
          ) : mode === "history" && prompt ? (
            <Box sx={{ height: EDITOR_HEIGHT, overflow: "auto", border: 1, borderColor: "divider", borderRadius: 1, p: 2 }}>
              {revisions.error && <Alert severity="error">{revisions.error.message}</Alert>}
              {revisions.isPending && <Typography variant="body2">Loading history…</Typography>}
              <Stack spacing={2}>
                <Stack spacing={0.5} aria-label="Revisions">
                  {revisions.data?.map((revision) => (
                    <Button
                      key={revision.version}
                      variant={selected?.version === revision.version ? "outlined" : "text"}
                      onClick={() => setSelectedVersion(revision.version)}
                      sx={{ justifyContent: "flex-start", textAlign: "left", textTransform: "none" }}
                    >
                      <Stack spacing={0.25} sx={{ alignItems: "flex-start" }}>
                        <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
                          <Typography variant="body2" sx={{ fontWeight: 600 }}>v{revision.version}</Typography>
                          {revision.version === version && <Chip label="Current" size="small" />}
                          <Typography variant="caption" title={new Date(revision.created_at).toLocaleString()} sx={{ color: "text.secondary" }}>
                            {relativeTime(revision.created_at)}
                          </Typography>
                        </Stack>
                        {revision.reason && <Typography variant="caption" sx={{ color: "text.secondary" }}>{revision.reason}</Typography>}
                      </Stack>
                    </Button>
                  ))}
                </Stack>
                {selected && (
                  <Stack spacing={1}>
                    <Typography variant="subtitle2">v{selected.version} · {selected.name}</Typography>
                    <Box role="region" aria-label="Revision body" sx={{ borderTop: 1, borderColor: "divider", pt: 1 }}>
                      <MarkdownView source={selected.body} />
                    </Box>
                    {selected.version !== version && (
                      <Stack spacing={0.5} sx={{ alignItems: "flex-start" }}>
                        <Button variant="outlined" disabled={dirty || restore.isPending} onClick={() => setRestoring({ id: prompt.id, version: selected.version })}>
                          Restore this version
                        </Button>
                        {dirty && <Typography variant="caption" sx={{ color: "warning.main" }}>Save or discard unsaved changes before restoring.</Typography>}
                      </Stack>
                    )}
                  </Stack>
                )}
              </Stack>
            </Box>
          ) : (
            <Box
              role="region"
              aria-label="Prompt preview"
              sx={{ height: EDITOR_HEIGHT, overflow: "auto", px: 2, py: 1.5, border: 1, borderColor: "divider", borderRadius: 1 }}
            >
              {form.body.trim() ? (
                <MarkdownView source={form.body} />
              ) : (
                <Typography variant="body2" sx={{ color: "text.secondary" }}>
                  Nothing to preview yet.
                </Typography>
              )}
            </Box>
          )}
          <Stack
            direction="row"
            spacing={2}
            useFlexGap
            sx={{ alignItems: "center", flexWrap: "wrap" }}>
            <Stack
              direction="row"
              spacing={0.75}
              useFlexGap
              sx={{ alignItems: "center", flexWrap: "wrap", flex: 1 }}>
              <Typography variant="caption" sx={{ color: "text.secondary" }}>
                {prompt?.used_by.length ? "Used by" : "Not used by any agent"}
              </Typography>
              {prompt?.used_by.map((name) => <Chip key={name} label={name} size="small" variant="outlined" />)}
            </Stack>
            <Typography variant="caption" color={tooLong ? "error" : "text.secondary"}>
              {form.body.length.toLocaleString("en-US")} / {PROMPT_MAX.toLocaleString("en-US")}
            </Typography>
          </Stack>
          {prompt && prompt.used_by.length > 0 && (
            <Typography variant="caption" sx={{ color: "text.secondary" }}>
              Saved changes apply to these agents from their next run.
            </Typography>
          )}
        </Stack>
      </FormPanel>
      {restoring && (
        <ConfirmDialog
          title={`Restore version ${restoring.version}?`}
          confirmLabel="Restore"
          busy={restore.isPending}
          onConfirm={() => { if (!dirty) restore.mutate(restoring); }}
          onClose={() => { setRestoring(null); restore.reset(); }}
        >
          It becomes version {version + 1}; nothing is lost.
        </ConfirmDialog>
      )}
    </>
  );
}
