import { applyQuery, matchesSearch, normalize, optionsFrom, paginate, type FilterDef } from "./query";

interface Row {
  name: string;
  cli: string;
  turns: number | null;
}

const ROWS: Row[] = [
  { name: "Città review", cli: "claude", turns: 3 },
  { name: "Author", cli: "pi", turns: null },
  { name: "Reviewer", cli: "claude", turns: 10 },
  { name: "nightly", cli: "opencode", turns: 2 },
];

const CLI: FilterDef<Row> = { key: "cli", label: "CLI", options: [], match: (r, v) => r.cli === v };

describe("query", () => {
  it("normalizes and matches every word in any order", () => {
    expect(normalize("Città")).toBe("citta");
    expect(matchesSearch("Città review", "REVIEW citta")).toBe(true);
    expect(matchesSearch("Città review", "review author")).toBe(false);
    expect(matchesSearch("anything", "   ")).toBe(true);
  });

  it("searches, filters and sorts with missing values last", () => {
    const names = (rows: Row[]) => rows.map((r) => r.name);
    expect(names(applyQuery(ROWS, { search: "review", searchText: (r) => r.name }))).toEqual(["Città review", "Reviewer"]);
    expect(names(applyQuery(ROWS, { search: "review" }))).toHaveLength(4); // no searchText: nothing to search
    expect(names(applyQuery(ROWS, { filters: [CLI], values: { cli: "claude" } }))).toEqual(["Città review", "Reviewer"]);
    expect(names(applyQuery(ROWS, { filters: [CLI], values: { cli: "" } }))).toHaveLength(4);
    const byTurns = (dir: "asc" | "desc") =>
      names(applyQuery(ROWS, { sort: { key: "turns", dir }, sortValue: (r) => r.turns }));
    expect(byTurns("asc")).toEqual(["nightly", "Città review", "Reviewer", "Author"]);
    expect(byTurns("desc")).toEqual(["Reviewer", "Città review", "nightly", "Author"]);
    expect(names(applyQuery(ROWS, { sort: { key: "name", dir: "asc" }, sortValue: (r) => r.name }))).toEqual([
      "Author",
      "Città review",
      "nightly",
      "Reviewer",
    ]);
    const tie = applyQuery(ROWS, { sort: { key: "cli", dir: "asc" }, sortValue: (r) => (r.cli === "claude" ? "" : "x") });
    expect(names(tie).slice(-2)).toEqual(["Città review", "Reviewer"]); // stable among missing values
  });

  it("paginates and clamps the page", () => {
    expect(paginate([1, 2, 3, 4, 5], 1, 2)).toEqual({ rows: [3, 4], page: 1 });
    expect(paginate([1, 2, 3], 9, 2)).toEqual({ rows: [3], page: 1 });
    expect(paginate([], 3, 2)).toEqual({ rows: [], page: 0 });
    expect(paginate([1], -1, 2)).toEqual({ rows: [1], page: 0 });
  });

  it("builds filter options from distinct values", () => {
    expect(optionsFrom(ROWS, (r) => r.cli)).toEqual([
      { value: "claude", label: "claude" },
      { value: "opencode", label: "opencode" },
      { value: "pi", label: "pi" },
    ]);
    expect(optionsFrom(ROWS, (r) => (r.turns ? null : r.cli), (v) => v.toUpperCase())).toEqual([{ value: "pi", label: "PI" }]);
  });
});
