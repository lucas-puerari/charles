import Box from "@mui/material/Box";

/** A Notion object in a picker: its title, plus a short id so same-named ones ("Untitled") can be told apart. */
export function OptionLabel({ title, id }: { title: string; id: string }) {
  return (
    <Box component="span" sx={{ display: "flex", justifyContent: "space-between", gap: 2, width: "100%" }}>
      <span>{title}</span>
      <Box component="span" sx={{ color: "text.secondary", fontFamily: "monospace", fontSize: 12 }}>
        {id.replace(/-/g, "").slice(0, 8)}
      </Box>
    </Box>
  );
}
