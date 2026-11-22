export interface Row {
  id: number;
  name: string;
  cli: string;
}

export const ROWS: Row[] = Array.from({ length: 30 }, (_, i) => ({ id: i + 1, name: `Agent ${i + 1}`, cli: i % 3 === 0 ? "pi" : "claude" }));
