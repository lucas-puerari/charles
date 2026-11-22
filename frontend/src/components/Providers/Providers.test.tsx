import { useTheme } from "@mui/material/styles";
import { useQueryClient } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";

import { Providers } from "@/components/Providers";

function Probe() {
  const client = useQueryClient();
  const theme = useTheme();
  const { refetchInterval, retry, staleTime } = client.getDefaultOptions().queries ?? {};
  return (
    <p>
      {`poll ${String(refetchInterval)} retry ${String(retry)} stale ${String(staleTime)} radius ${String(theme.shape.borderRadius)}`}
    </p>
  );
}

describe("Providers", () => {
  it("gives its children the console theme and a polling query client", () => {
    render(
      <Providers>
        <Probe />
      </Providers>,
    );
    expect(screen.getByText("poll 5000 retry 1 stale 2000 radius 4")).toBeInTheDocument();
  });

  it("keeps the same query client across renders", () => {
    const seen: unknown[] = [];
    function Capture() {
      seen.push(useQueryClient());
      return null;
    }
    const { rerender } = render(
      <Providers>
        <Capture />
      </Providers>,
    );
    rerender(
      <Providers>
        <Capture />
      </Providers>,
    );
    expect(seen.length).toBeGreaterThanOrEqual(2);
    expect(new Set(seen).size).toBe(1);
  });
});
