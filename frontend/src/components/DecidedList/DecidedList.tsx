"use client";

import OpenInNewOutlined from "@mui/icons-material/OpenInNewOutlined";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useQuery } from "@tanstack/react-query";

import { CardSection } from "@/ui-kit";
import { api, type ProposalMessage, type ProposalOut } from "@/lib/api";
import { relativeTime } from "@/lib/format";
import { decisionOf, oneLine } from "@/components/ProposalChat";

const WHO: Record<ProposalMessage["role"], string> = { user: "You", agent: "Agent", charles: "Charles" };

/** One decision taken: what it was about, what you answered, and who closed it and how. */
function Decided({ proposal: p }: { proposal: ProposalOut }) {
  const { answer, closing } = decisionOf(p);
  return (
    <Stack spacing={0.25} role="listitem" aria-label={`Decided: ${p.title}`}>
      <Typography variant="body2" sx={{ fontWeight: 600, display: "flex", alignItems: "center", gap: 0.5 }}>
        {p.url ? (
          <Link href={p.url} target="_blank" rel="noopener noreferrer" underline="hover" color="inherit" sx={{ display: "inline-flex", alignItems: "center", gap: 0.5 }}>
            {p.title} <OpenInNewOutlined sx={{ fontSize: 12 }} />
          </Link>
        ) : (
          p.title
        )}
      </Typography>
      {answer && (
        <Typography variant="caption" sx={{ color: "text.secondary" }} noWrap title={answer.text}>
          You answered: {oneLine(answer.text)}
        </Typography>
      )}
      {closing && (
        <Typography variant="caption" sx={{ color: "text.secondary" }} noWrap title={closing.text}>
          {WHO[closing.role]} closed it{p.resolved_at ? ` ${relativeTime(p.resolved_at)}` : ""}: {oneLine(closing.text)}
        </Typography>
      )}
    </Stack>
  );
}

/**
 * The decisions already taken on an item (closed proposals), newest first: what agents asked and how it ended.
 * Nothing shows while there are none, or while they load.
 */
export function DecidedList({ itemRef }: { itemRef: string }) {
  const { data } = useQuery({ queryKey: ["proposals", "closed", itemRef], queryFn: () => api.closedProposals(itemRef) });
  const rows = Array.isArray(data) ? data : [];
  if (rows.length === 0) return null;
  return (
    <CardSection title="Decided">
      <Stack spacing={1.25} role="list" aria-label="Decisions taken">
        {rows.map((p) => (
          <Decided key={p.id} proposal={p} />
        ))}
      </Stack>
    </CardSection>
  );
}
