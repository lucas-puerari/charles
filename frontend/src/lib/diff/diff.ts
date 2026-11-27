/** One line of a diff: kept, added, removed, or a hunk marker between separate parts. */
export interface DiffLine {
  kind: "context" | "add" | "del" | "hunk";
  text: string;
}

/** Above this many line pairs the diff skips the alignment: old lines all go, new lines all come. */
const MAX_CELLS = 4_000_000;

const linesOf = (text: string): string[] => (text === "" ? [] : text.split("\n"));

/**
 * Line diff of two texts (longest common subsequence): kept lines show as context, so a one-line change in a
 * ten-line block reads as one line removed and one added, not ten of each.
 */
export function lineDiff(before: string, after: string): DiffLine[] {
  const a = linesOf(before);
  const b = linesOf(after);
  if (a.length * b.length > MAX_CELLS) {
    return [
      ...a.map((text): DiffLine => ({ kind: "del", text })),
      ...b.map((text): DiffLine => ({ kind: "add", text })),
    ];
  }
  // lcs[i][j]: length of the longest common subsequence of a[i..] and b[j..].
  const width = b.length + 1;
  const lcs = new Uint32Array((a.length + 1) * width);
  // Always in bounds (the table has a row and a column past the last line): Number() only narrows the type.
  const cell = (i: number, j: number): number => Number(lcs[i * width + j]);
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i * width + j] = a[i] === b[j] ? cell(i + 1, j + 1) + 1 : Math.max(cell(i + 1, j), cell(i, j + 1));
    }
  }
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  // In bounds too: String() only narrows the type.
  while (i < a.length && j < b.length) {
    const left = String(a[i]);
    const right = String(b[j]);
    if (left === right) {
      out.push({ kind: "context", text: left });
      i++;
      j++;
    } else if (cell(i + 1, j) >= cell(i, j + 1)) {
      out.push({ kind: "del", text: left });
      i++;
    } else {
      out.push({ kind: "add", text: right });
      j++;
    }
  }
  for (const text of a.slice(i)) out.push({ kind: "del", text });
  for (const text of b.slice(j)) out.push({ kind: "add", text });
  return out;
}

/** The lines of a patch (unified diff, or the ``*** Begin Patch`` format), each as what its first character says. */
export function patchLines(patch: string): DiffLine[] {
  return linesOf(patch.replace(/\n$/, "")).map((text): DiffLine => {
    if (text.startsWith("@@") || text.startsWith("***")) return { kind: "hunk", text };
    if (text.startsWith("+") && !text.startsWith("+++")) return { kind: "add", text: text.slice(1) };
    if (text.startsWith("-") && !text.startsWith("---")) return { kind: "del", text: text.slice(1) };
    return { kind: "context", text: text.startsWith(" ") ? text.slice(1) : text };
  });
}

/** Lines added and removed. */
export function diffStat(lines: DiffLine[]): { added: number; removed: number } {
  return {
    added: lines.filter((l) => l.kind === "add").length,
    removed: lines.filter((l) => l.kind === "del").length,
  };
}
