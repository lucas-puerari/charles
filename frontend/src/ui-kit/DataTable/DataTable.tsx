"use client";

import Button from "@mui/material/Button";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TablePagination from "@mui/material/TablePagination";
import TableRow from "@mui/material/TableRow";
import TableSortLabel from "@mui/material/TableSortLabel";
import Typography from "@mui/material/Typography";
import { useMemo, useState, type ReactNode } from "react";

import {
  applyQuery,
  paginate,
  type FilterDef,
  type Sort,
  type SortValue,
} from "@/lib/query";

import { FilterSelect } from "../FilterSelect";
import { SearchField } from "../SearchField";

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  /** Makes the column sortable by this value. */
  sortValue?: (row: T) => SortValue;
  align?: "left" | "right";
  width?: number | string;
  /** Hidden on screens narrower than this breakpoint. */
  hideBelow?: "sm" | "md";
  /** Keeps the cell on one line (short values: times, statuses). */
  nowrap?: boolean;
  /** Takes the room left by the other columns and cuts long text with "…", so the table never scrolls sideways. */
  grow?: boolean;
}

const GROW = {
  width: "100%",
  maxWidth: 0,
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
} as const;

const hidden = (below?: "sm" | "md") =>
  below ? { display: { xs: "none", [below]: "table-cell" } } : {};

/**
 * A table over rows held in memory: optional text search, filters, sortable columns and pagination.
 * The toolbar only appears when there is something to search or filter; pagination only past one page.
 * With no rows to show, the table keeps its toolbar and headers, and one row says there are none of ``items``.
 */
export function DataTable<T>({
  rows,
  columns,
  rowKey,
  searchText,
  searchPlaceholder = "Search",
  filters = [],
  initialSort = null,
  initialFilters = {},
  pageSize = 10,
  pageSizeOptions = [10, 25, 50, 100],
  items,
  empty,
  rowActions,
  toolbar,
  label,
  onRowClick,
  selectedKey,
}: {
  rows: readonly T[];
  columns: Column<T>[];
  rowKey: (row: T) => string | number;
  /** The text a row is searched by; enables the search box. */
  searchText?: (row: T) => string;
  searchPlaceholder?: string;
  filters?: FilterDef<T>[];
  initialSort?: Sort | null;
  /** Filter values to start with, by filter key (e.g. from the URL). */
  initialFilters?: Record<string, string>;
  pageSize?: number;
  pageSizeOptions?: number[];
  /** What the rows are, plural and lowercase ("agents"): the empty row names them. */
  items: string;
  /** The empty row's text when there are no rows at all; "No <items> yet." by default. */
  empty?: ReactNode;
  rowActions?: (row: T) => ReactNode;
  /** Extra controls on the right of the toolbar. */
  toolbar?: ReactNode;
  /** Accessible name of the table. */
  label?: string;
  /** Makes rows clickable (and reachable with Tab + Enter), e.g. to open a detail view. */
  onRowClick?: (row: T) => void;
  /** Key of the row shown as selected. */
  selectedKey?: string | number | null;
}) {
  const [search, setSearch] = useState("");
  const [values, setValues] = useState<Record<string, string>>(initialFilters);
  const [sort, setSort] = useState<Sort | null>(initialSort);
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(pageSize);

  const byKey = useMemo(
    () => new Map(columns.map((c) => [c.key, c])),
    [columns],
  );
  const shown = useMemo(
    () =>
      applyQuery(rows, {
        search,
        searchText,
        filters,
        values,
        sort,
        sortValue: (row, key) => byKey.get(key)?.sortValue?.(row),
      }),
    [rows, search, searchText, filters, values, sort, byKey],
  );
  const current = paginate(shown, page, size);
  const narrowed =
    Boolean(search.trim()) || Object.values(values).some(Boolean);
  const hasToolbar =
    Boolean(searchText) || filters.length > 0 || Boolean(toolbar);

  const reset = () => {
    setSearch("");
    setValues({});
    setPage(0);
  };
  const toggleSort = (key: string) => {
    setSort((s) =>
      s?.key === key
        ? s.dir === "asc"
          ? { key, dir: "desc" }
          : null
        : { key, dir: "asc" },
    );
    setPage(0);
  };

  const span = columns.length + (rowActions ? 1 : 0);

  return (
    <Stack spacing={1.5}>
      {hasToolbar && (
        <Stack
          direction={{ xs: "column", sm: "row" }}
          spacing={1}
          useFlexGap
          sx={{
            alignItems: { sm: "center" },
            flexWrap: "wrap"
          }}>
          {searchText && (
            <SearchField
              value={search}
              placeholder={searchPlaceholder}
              onChange={(v) => {
                setSearch(v);
                setPage(0);
              }}
            />
          )}
          {filters.map((f) => (
            <FilterSelect
              key={f.key}
              label={f.label}
              value={values[f.key] ?? ""}
              options={f.options}
              onChange={(value) => {
                setValues((v) => ({ ...v, [f.key]: value }));
                setPage(0);
              }}
            />
          ))}
          {narrowed && (
            <Button size="small" onClick={reset}>
              Clear
            </Button>
          )}
          <Stack
            direction="row"
            spacing={1}
            sx={{
              alignItems: "center",
              ml: { sm: "auto" }
            }}>
            {narrowed && (
              <Typography variant="caption" sx={{ color: "text.secondary" }}>
                {shown.length} of {rows.length}
              </Typography>
            )}
            {toolbar}
          </Stack>
        </Stack>
      )}
      {/* Only the rows scroll sideways (on narrow screens); the pagination footer stays put under them. */}
      <Paper variant="outlined" sx={{ overflow: "hidden" }}>
          <TableContainer>
            <Table
              size="small"
              aria-label={label}
              sx={{ "& a": { color: "primary.main" } }}
            >
              <TableHead>
                <TableRow>
                  {columns.map((c) => (
                    <TableCell
                      key={c.key}
                      align={c.align}
                      sx={{
                        width: c.width,
                        whiteSpace: "nowrap",
                        ...hidden(c.hideBelow),
                      }}
                      sortDirection={sort?.key === c.key ? sort.dir : false}
                    >
                      {c.sortValue ? (
                        <TableSortLabel
                          active={sort?.key === c.key}
                          direction={sort?.key === c.key ? sort.dir : "asc"}
                          onClick={() => toggleSort(c.key)}
                        >
                          {c.header}
                        </TableSortLabel>
                      ) : (
                        c.header
                      )}
                    </TableCell>
                  ))}
                  {rowActions && (
                    <TableCell align="right" sx={{ whiteSpace: "nowrap" }}>
                      Actions
                    </TableCell>
                  )}
                </TableRow>
              </TableHead>
              <TableBody>
                {shown.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={span} sx={{ py: 3, color: "text.secondary" }}>
                      {rows.length > 0 ? (
                        <Stack
                          direction="row"
                          spacing={1}
                          useFlexGap
                          sx={{ alignItems: "center", flexWrap: "wrap" }}>
                          <span>{`No ${items} match the search or filters.`}</span>
                          <Button size="small" onClick={reset}>
                            Clear search and filters
                          </Button>
                        </Stack>
                      ) : (
                        (empty ?? `No ${items} yet.`)
                      )}
                    </TableCell>
                  </TableRow>
                )}
                {current.rows.map((row) => (
                  <TableRow
                    key={rowKey(row)}
                    hover
                    selected={
                      selectedKey !== undefined &&
                      selectedKey !== null &&
                      rowKey(row) === selectedKey
                    }
                    onClick={onRowClick ? () => onRowClick(row) : undefined}
                    onKeyDown={
                      onRowClick
                        ? (e) => {
                            if (
                              e.key === "Enter" &&
                              e.target === e.currentTarget
                            )
                              onRowClick(row);
                          }
                        : undefined
                    }
                    tabIndex={onRowClick ? 0 : undefined}
                    sx={onRowClick ? { cursor: "pointer" } : undefined}
                  >
                    {columns.map((c) => (
                      <TableCell
                        key={c.key}
                        align={c.align}
                        sx={{
                          ...hidden(c.hideBelow),
                          ...(c.nowrap ? { whiteSpace: "nowrap" } : {}),
                          ...(c.grow ? GROW : {}),
                        }}
                      >
                        {c.render(row)}
                      </TableCell>
                    ))}
                    {rowActions && (
                      // Buttons in the row act on their own: they never open the row.
                      <TableCell
                        align="right"
                        sx={{ whiteSpace: "nowrap", width: 1 }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        {rowActions(row)}
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
          {shown.length > Math.min(...pageSizeOptions, size) && (
            <TablePagination
              component="div"
              sx={{
                overflow: "visible",
                borderTop: 1,
                borderColor: "divider",
                // MUI's spacer is `flex: 1 1 100%`: with wrapping it fills a line alone and pushes the
                // count and arrows to the left of the next one. Keep them right-aligned, wrapped or not.
                "& .MuiToolbar-root": { flexWrap: "wrap", justifyContent: "flex-end" },
                "& .MuiTablePagination-spacer": { flex: "1 1 0" },
              }}
              count={shown.length}
              page={current.page}
              rowsPerPage={size}
              rowsPerPageOptions={pageSizeOptions}
              onPageChange={(_e, p) => setPage(p)}
              onRowsPerPageChange={(e) => {
                setSize(Number(e.target.value));
                setPage(0);
              }}
            />
          )}
        </Paper>
    </Stack>
  );
}
