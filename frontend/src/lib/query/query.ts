// Client-side list queries shared by the base components: text search, filters, sorting, pagination.

export type SortDir = "asc" | "desc";
export type SortValue = string | number | null | undefined;

export interface Sort {
  key: string;
  dir: SortDir;
}

/** A filter on one property: a choice among ``options``; the empty value means "any". */
export interface FilterDef<T> {
  key: string;
  label: string;
  options: Option[];
  match: (row: T, value: string) => boolean;
}

export interface Option {
  value: string;
  label: string;
}

export interface Query<T> {
  search?: string;
  searchText?: (row: T) => string;
  filters?: FilterDef<T>[];
  values?: Record<string, string>;
  sort?: Sort | null;
  sortValue?: (row: T, key: string) => SortValue;
}

/** Lower case, accents removed: "Città" matches "citta". */
export function normalize(text: string): string {
  return text.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

/** Every word of ``search`` appears somewhere in ``text``, in any order. */
export function matchesSearch(text: string, search: string): boolean {
  const haystack = normalize(text);
  return normalize(search)
    .split(/\s+/)
    .filter(Boolean)
    .every((word) => haystack.includes(word));
}

function compare(a: SortValue, b: SortValue): number {
  // Missing values always last, whatever the direction is (handled by the caller).
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: "base" });
}

/** Search, then filters, then a stable sort. Returns a new array. */
export function applyQuery<T>(rows: readonly T[], q: Query<T>): T[] {
  let out = rows.slice();
  const { search, searchText } = q;
  if (search?.trim() && searchText) out = out.filter((row) => matchesSearch(searchText(row), search));
  for (const f of q.filters ?? []) {
    const value = q.values?.[f.key];
    if (value) out = out.filter((row) => f.match(row, value));
  }
  const { sort, sortValue } = q;
  if (sort && sortValue) {
    const sign = sort.dir === "asc" ? 1 : -1;
    out = out
      .map((row, index) => ({ row, index, value: sortValue(row, sort.key) }))
      .sort((a, b) => {
        const aMissing = a.value === null || a.value === undefined || a.value === "";
        const bMissing = b.value === null || b.value === undefined || b.value === "";
        if (aMissing !== bMissing) return aMissing ? 1 : -1;
        return (aMissing ? 0 : sign * compare(a.value, b.value)) || a.index - b.index;
      })
      .map((x) => x.row);
  }
  return out;
}

/** The rows of one page (``page`` starts at 0); a page past the end shows the last one. */
export function paginate<T>(rows: readonly T[], page: number, size: number): { rows: T[]; page: number } {
  const last = Math.max(0, Math.ceil(rows.length / size) - 1);
  const current = Math.min(Math.max(0, page), last);
  return { rows: rows.slice(current * size, current * size + size), page: current };
}

/** Distinct values of ``pick`` across ``rows`` as filter options, sorted by label. */
export function optionsFrom<T>(rows: readonly T[], pick: (row: T) => string | null | undefined, label = (v: string) => v): Option[] {
  const values = new Set<string>();
  for (const row of rows) {
    const v = pick(row);
    if (v) values.add(v);
  }
  return [...values].map((value) => ({ value, label: label(value) })).sort((a, b) => a.label.localeCompare(b.label));
}
