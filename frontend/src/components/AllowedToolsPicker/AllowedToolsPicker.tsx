"use client";

import Autocomplete from "@mui/material/Autocomplete";
import Chip from "@mui/material/Chip";
import TextField from "@mui/material/TextField";

/** Rules most agents that work with git and GitLab need; any other rule can be typed. */
export const SUGGESTED_TOOLS = [
  "Bash(git:*)",
  "Bash(glab api:*)",
  "Bash(glab mr:*)",
  "Bash(jq:*)",
  "Bash(python3:*)",
  // Edit rules cover every file-writing tool (claude ignores Write(...) rules).
  "Edit(~/.charles/**)",
];

/**
 * Permission rules the CLI may use without asking. A scheduled or headless run cannot ask, so anything
 * not listed here is refused. Only claude has permission prompts; other CLIs ignore the list.
 */
export function AllowedToolsPicker({
  cli,
  value,
  onChange,
}: {
  cli: string;
  value: string[];
  onChange: (tools: string[]) => void;
}) {
  const applies = cli === "claude";
  return (
    <Autocomplete<string, true, false, true>
      multiple
      freeSolo
      options={SUGGESTED_TOOLS.filter((t) => !value.includes(t))}
      value={value}
      // A rule is one comma-free word group: pasting "a, b" adds both.
      onChange={(_e, next) =>
        onChange([
          ...new Set(
            next
              .flatMap((t) => t.split(","))
              .map((t) => t.trim())
              .filter(Boolean),
          ),
        ])
      }
      renderValue={(tools, getItemProps) =>
        tools.map((tool, index) => {
          const { key, ...props } = getItemProps({ index });
          return (
            <Chip
              key={key}
              size="small"
              variant="outlined"
              label={tool}
              sx={{ fontFamily: "monospace" }}
              {...props}
            />
          );
        })
      }
      renderInput={(params) => (
        <TextField
          {...params}
          label="Allowed commands"
          placeholder={value.length ? "" : "Bash(git:*)"}
          helperText={
            applies
              ? "Runs of this agent use these without asking (they cannot ask). Type a rule and press Enter."
              : `${cli} does not ask for permissions: this list only applies to claude.`
          }
        />
      )}
    />
  );
}
