import Box from "@mui/material/Box";

const BRANDS: Record<string, { image: string; label: string }> = {
  claude: { image: "claude", label: "Claude" },
  codex: { image: "codex", label: "Codex" },
  github: { image: "github", label: "GitHub" },
  gitlab: { image: "gitlab", label: "GitLab" },
  notion: { image: "notion", label: "Notion" },
  opencode: { image: "opencode", label: "opencode" },
  pi: { image: "pi", label: "pi" },
};

/** The logo of a brand (a provider's, from the catalog, or an agent CLI's); nothing for one Charles has no logo of. */
export function BrandIcon({ kind, size = 20 }: { kind: string | null; size?: number }) {
  const brand = kind ? BRANDS[kind] : undefined;
  if (!brand) return null;
  return (
    <Box
      component="img"
      src={`/brands/${brand.image}.svg`}
      alt={brand.label}
      sx={{ width: size, height: size, flexShrink: 0 }}
    />
  );
}
