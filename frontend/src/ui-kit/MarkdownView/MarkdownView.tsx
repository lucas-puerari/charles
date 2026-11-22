"use client";

import Box from "@mui/material/Box";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/**
 * Markdown rendered for reading (GitHub flavored: tables, task lists). Raw HTML in the source is
 * shown as text, never executed. Links open in a new tab.
 */
export function MarkdownView({ source }: { source: string }) {
  return (
    <Box
      sx={{
        fontSize: 14,
        lineHeight: 1.6,
        overflowWrap: "anywhere",
        "& > :first-of-type": { mt: 0 },
        "& h1, & h2, & h3, & h4": { mt: 2.5, mb: 1, lineHeight: 1.3 },
        "& h1": { fontSize: 22 },
        "& h2": { fontSize: 18 },
        "& h3": { fontSize: 16 },
        "& p, & ul, & ol, & pre, & table, & blockquote": { my: 1 },
        "& ul, & ol": { pl: 3 },
        "& code": { fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: 12.5, px: 0.5, borderRadius: 0.5, bgcolor: "action.hover" },
        "& pre": { p: 1.5, borderRadius: 1, bgcolor: "action.hover", overflow: "auto" },
        "& pre code": { p: 0, bgcolor: "transparent" },
        "& blockquote": { pl: 2, ml: 0, borderLeft: 3, borderColor: "divider", color: "text.secondary" },
        "& table": { borderCollapse: "collapse", display: "block", overflow: "auto" },
        "& th, & td": { border: 1, borderColor: "divider", px: 1, py: 0.5, textAlign: "left" },
        "& a": { color: "primary.main" },
      }}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{ a: ({ node: _node, ...props }) => <a {...props} target="_blank" rel="noreferrer noopener" /> }}
      >
        {source}
      </ReactMarkdown>
    </Box>
  );
}
