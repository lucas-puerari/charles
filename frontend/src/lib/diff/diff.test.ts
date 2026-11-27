import { diffStat, lineDiff, patchLines } from "@/lib/diff";

describe("diff", () => {
  it("keeps common lines as context and shows only what changed", () => {
    expect(lineDiff("a\nb\nc", "a\nB\nc\nd")).toEqual([
      { kind: "context", text: "a" },
      { kind: "del", text: "b" },
      { kind: "add", text: "B" },
      { kind: "context", text: "c" },
      { kind: "add", text: "d" },
    ]);
  });

  it("removes trailing lines, and treats an empty text as no lines", () => {
    expect(lineDiff("a\nb", "a")).toEqual([{ kind: "context", text: "a" }, { kind: "del", text: "b" }]);
    expect(lineDiff("", "x")).toEqual([{ kind: "add", text: "x" }]);
    expect(lineDiff("x", "")).toEqual([{ kind: "del", text: "x" }]);
    expect(lineDiff("", "")).toEqual([]);
  });

  it("skips the alignment of huge texts: old lines go, new lines come", () => {
    const big = Array.from({ length: 2001 }, (_, i) => `l${i}`).join("\n");
    const lines = lineDiff(big, big);
    expect(lines).toHaveLength(4002);
    expect(lines[0]).toEqual({ kind: "del", text: "l0" });
    expect(lines.at(-1)).toEqual({ kind: "add", text: "l2000" });
  });

  it("reads a patch line by line", () => {
    expect(patchLines("*** Begin Patch\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n same\nbare\n")).toEqual([
      { kind: "hunk", text: "*** Begin Patch" },
      { kind: "context", text: "--- a/x" },
      { kind: "context", text: "+++ b/x" },
      { kind: "hunk", text: "@@ -1 +1 @@" },
      { kind: "del", text: "old" },
      { kind: "add", text: "new" },
      { kind: "context", text: "same" },
      { kind: "context", text: "bare" },
    ]);
  });

  it("counts lines added and removed", () => {
    expect(diffStat(lineDiff("a\nb", "a\nc\nd"))).toEqual({ added: 2, removed: 1 });
  });
});
