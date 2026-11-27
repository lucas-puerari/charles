import { fileChangeOf, inputOf, str } from "@/lib/toolCalls";

const call = (tool: string | null, input: unknown) => ({ tool, text: typeof input === "string" ? input : JSON.stringify(input) });

describe("toolCalls", () => {
  it("reads an input object, and nothing from broken JSON or other values", () => {
    expect(inputOf('{"a":1}')).toEqual({ a: 1 });
    expect(inputOf('{"a":1')).toBeNull();
    expect(inputOf("[1]")).toBeNull();
    expect(inputOf("null")).toBeNull();
    expect(str({ a: 1, b: "x" }, "a", "b")).toBe("x");
    expect(str({}, "a")).toBeNull();
  });

  it("reads Claude's Edit and MultiEdit as a diff", () => {
    expect(fileChangeOf(call("Edit", { file_path: "/a.py", old_string: "x\ny", new_string: "x\nz" }))).toEqual({
      kind: "edit",
      path: "/a.py",
      lines: [
        { kind: "context", text: "x" },
        { kind: "del", text: "y" },
        { kind: "add", text: "z" },
      ],
    });
    const multi = fileChangeOf(call("MultiEdit", { file_path: "/a.py", edits: [{ old_string: "a", new_string: "b" }, { old_string: "c", new_string: "d" }] }));
    expect(multi?.kind === "edit" && multi.lines.map((l) => l.kind)).toEqual(["del", "add", "hunk", "del", "add"]);
  });

  it("reads opencode's and pi's edits, skipping malformed parts", () => {
    expect(fileChangeOf(call("edit", { filePath: "/b.ts", oldString: "1", newString: "2" }))?.path).toBe("/b.ts");
    const pi = fileChangeOf(call("edit", { path: "c.ts", edits: [{ oldText: "a", newText: "b" }, null, { oldText: "only" }] }));
    expect(pi).toEqual({ kind: "edit", path: "c.ts", lines: [{ kind: "del", text: "a" }, { kind: "add", text: "b" }] });
    expect(fileChangeOf(call("edit", { path: "c.ts", edits: [{ oldText: "a" }] }))).toBeNull();
  });

  it("reads a write as its content, and a patch as its lines", () => {
    expect(fileChangeOf(call("Write", { file_path: "/n.md", content: "# Hi" }))).toEqual({ kind: "write", path: "/n.md", content: "# Hi" });
    expect(fileChangeOf(call("write", { filePath: "/n.md" }))).toBeNull();
    expect(fileChangeOf(call("apply_patch", { patchText: "+a" }))).toEqual({ kind: "patch", path: null, lines: [{ kind: "add", text: "a" }] });
    expect(fileChangeOf(call("patch", {}))).toBeNull();
  });

  it("reads codex's apply_patch, its patch as it is or under input", () => {
    const patch = "*** Begin Patch\n*** Update File: a.py\n@@\n-x\n+y\n*** End Patch";
    expect(fileChangeOf(call("apply_patch", patch))).toEqual({
      kind: "patch",
      path: null,
      lines: [
        { kind: "hunk", text: "*** Begin Patch" },
        { kind: "hunk", text: "*** Update File: a.py" },
        { kind: "hunk", text: "@@" },
        { kind: "del", text: "x" },
        { kind: "add", text: "y" },
        { kind: "hunk", text: "*** End Patch" },
      ],
    });
    expect(fileChangeOf(call("apply_patch", { input: "+a" }))).toEqual({ kind: "patch", path: null, lines: [{ kind: "add", text: "a" }] });
    expect(fileChangeOf(call("exec", patch))).toBeNull();
  });

  it("reads nothing from other tools, unnamed calls or a truncated input", () => {
    expect(fileChangeOf(call("Read", { file_path: "/a" }))).toBeNull();
    expect(fileChangeOf(call(null, { file_path: "/a", content: "x" }))).toBeNull();
    expect(fileChangeOf(call("Write", '{"file_path":"/a","content":"cut'))).toBeNull();
  });
});
