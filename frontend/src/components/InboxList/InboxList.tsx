"use client";

import ExpandLess from "@mui/icons-material/ExpandLess";
import ExpandMore from "@mui/icons-material/ExpandMore";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import IconButton from "@mui/material/IconButton";
import Paper from "@mui/material/Paper";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Stack from "@mui/material/Stack";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { FilterSelect, SearchField } from "@/ui-kit";
import { api, type ItemOut } from "@/lib/api";
import { toast } from "@/lib/toast";
import { NO_FILTER, filterOptions, isFiltered, loadJson, matches, saveJson, type InboxFilter } from "@/lib/inbox";
import { INBOX_TABS, SECTIONS, buildSections, groupByMr, isInboxItem, linkedItems, refOf, tabOf, type InboxTab, type Section, type SectionKey } from "@/lib/items";

import type { RowHandlers } from "@/components/FastActions";
import { InboxDetail } from "@/components/InboxDetail";
import { FIXED_CELLS, InboxHead, InboxRow, TAB_COLUMNS } from "@/components/InboxRow";
import { SnoozeMenu } from "@/components/SnoozeMenu";

const FILTER_KEY = "charles.inbox.filter";
// v3: the code sections became As author, As reviewer and Opened by bots.
const COLLAPSED_KEY = "charles.inbox.collapsed.v3";
const TAB_KEY = "charles.inbox.tab";
/** What each tab lists, for the row that says it has none. */
const TAB_ITEMS: Record<InboxTab, { items: string; none: string }> = {
  tasks: { items: "tasks", none: "No tasks need your attention." },
  code: { items: "merge or pull requests", none: "No merge or pull requests need your attention." },
  mentions: { items: "mentions", none: "No mentions or comments for you." },
};

const DEFAULT_COLLAPSED: Partial<Record<SectionKey, boolean>> = Object.fromEntries(SECTIONS.map((s) => [s.key, s.collapsed]));

function SectionHeader({
  section,
  columns,
  collapsed,
  selected,
  onToggle,
  onSelectAll,
}: {
  section: Section;
  /** Cells in a row of this tab: the header spans them all. */
  columns: number;
  collapsed: boolean;
  selected: Set<number>;
  onToggle: () => void;
  onSelectAll: (all: boolean) => void;
}) {
  const unread = section.items.filter((i) => i.unread).length;
  const picked = section.items.filter((i) => selected.has(i.id)).length;
  return (
    <TableRow sx={{ bgcolor: "action.hover" }}>
      <TableCell colSpan={columns} sx={{ py: 0.5 }}>
        <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
          <IconButton
            size="small"
            aria-label={`${collapsed ? "Expand" : "Collapse"} ${section.label}`}
            aria-expanded={!collapsed}
            onClick={onToggle}
          >
            {collapsed ? <ExpandMore fontSize="small" /> : <ExpandLess fontSize="small" />}
          </IconButton>
          {/* Also when collapsed: select a whole section without opening it. */}
          <Checkbox
            size="small"
            checked={picked > 0 && picked === section.items.length}
            indeterminate={picked > 0 && picked < section.items.length}
            onChange={(e) => onSelectAll(e.target.checked)}
            slotProps={{ input: { "aria-label": `Select all in ${section.label}` } }}
            sx={{ p: 0.5 }}
          />
          <Typography variant="subtitle2" component="h3">
            {section.label}
          </Typography>
          <Typography variant="body2" sx={{ color: "text.secondary" }}>
            {section.items.length}
          </Typography>
          {unread > 0 && (
            <Typography
              variant="caption"
              sx={{ color: "info.main", fontWeight: 600 }}>
              {unread} new
            </Typography>
          )}
          <Typography
            variant="caption"
            noWrap
            sx={{
              color: "text.secondary",
              display: { xs: "none", sm: "block" }
            }}>
            {section.hint}
          </Typography>
        </Stack>
      </TableCell>
    </TableRow>
  );
}

/** The remembered tab, else the first one with something open. */
function initialTab(items: ItemOut[]): InboxTab {
  const saved = loadJson<{ tab: string }>(TAB_KEY, { tab: "" }).tab;
  const known = INBOX_TABS.find((t) => t.key === saved);
  if (known) return known.key;
  return INBOX_TABS.find((t) => items.some((i) => isInboxItem(i) && tabOf(i) === t.key))?.key ?? "code";
}

/** The inbox: tabs by kind of work, each one list in sections by next action, a details panel, filters and selection. */
/** Why a decision closes when you mark its item Done. */
const DONE_WITH_ITEM = "Closed with its item: you marked it Done.";

export function InboxList({
  items,
  snoozed,
  onStartSession,
  focus = null,
}: {
  items: ItemOut[];
  snoozed: ItemOut[];
  onStartSession: (item: ItemOut) => void;
  /** Open this item's details, on its tab (from elsewhere on the page: "Needs you"); a new object each time. */
  focus?: { id: number } | null;
}) {
  const queryClient = useQueryClient();
  const [tab, setTabState] = useState<InboxTab>(() => initialTab(items));
  // The tab already picks the source: an old saved source filter must not hide items.
  const [filter, setFilterState] = useState<InboxFilter>(() => ({ ...loadJson(FILTER_KEY, NO_FILTER), source: "" }));
  const [collapsed, setCollapsedState] = useState<Partial<Record<SectionKey, boolean>>>(() => loadJson(COLLAPSED_KEY, DEFAULT_COLLAPSED));
  const [detail, setDetail] = useState<number | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [snoozeFor, setSnoozeFor] = useState<{ ids: number[]; anchor: HTMLElement } | null>(null);

  // One row per merge request: its open items (CI, threads, conflicts) act together.
  const open = groupByMr(items.filter(isInboxItem));
  const later = groupByMr(snoozed.filter(isInboxItem));
  const members = new Map([...open.members, ...later.members]);
  /** The ids of every item behind the given rows. */
  const expand = (ids: number[]) => [...new Set(ids.flatMap((id) => members.get(id)?.map((m) => m.id) ?? [id]))];
  const all = [...open.leads, ...later.leads];
  // Decisions agents left on an item: its row says Decide, its details hold the chat (all of them: "Needs you").
  const proposalQuery = useQuery({ queryKey: ["proposals"], queryFn: api.proposals });
  const proposals = Array.isArray(proposalQuery.data) ? proposalQuery.data : [];
  const proposalsOf = (item: ItemOut) => proposals.filter((p) => p.ref === refOf(item));
  const byId = new Map(all.map((i) => [i.id, i]));
  // A request from outside to open an item: handled once, while rendering (no effect, no extra render pass).
  const [focused, setFocused] = useState(focus);
  if (focus !== focused) {
    setFocused(focus);
    const target = focus ? byId.get(focus.id) : undefined;
    if (target) {
      setTabState(tabOf(target));
      setDetail(target.id);
    }
  }
  const inTab = (i: ItemOut) => tabOf(i) === tab;
  const sections = buildSections(
    open.leads.filter((i) => inTab(i) && matches(i, filter)),
    later.leads.filter((i) => inTab(i) && matches(i, filter)),
  );
  const options = filterOptions(all.filter(inTab));
  const detailItem = detail !== null ? byId.get(detail) : undefined;

  const setFilter = (f: InboxFilter) => {
    setFilterState(f);
    saveJson(FILTER_KEY, f);
  };
  const setTab = (next: InboxTab) => {
    setTabState(next);
    saveJson(TAB_KEY, { tab: next });
    setSelected(new Set());
    setDetail(null);
  };
  const toggleSection = (key: SectionKey) => {
    const next = { ...collapsed, [key]: !collapsed[key] };
    setCollapsedState(next);
    saveJson(COLLAPSED_KEY, next);
  };
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["inbox"] });
  // Done, snooze and read state are quick and frequent: only a failure says something (a toast).
  const run = (work: Promise<unknown>) => void work.catch(toast.error).finally(refresh);
  /** The selection when the item is part of it, else the item alone. */
  const targets = (item: ItemOut) => (selected.has(item.id) ? [...selected] : [item.id]);

  const done = (ids: number[]) => {
    // Done on an MR also closes what agents left to you on it: otherwise it would wait unseen. Its chat says why,
    // so the next agent reads it as closed with the item, not as options you turned down.
    const refs = new Set(ids.map((id) => {
      const item = byId.get(id);
      return item ? refOf(item) : null;
    }));
    const dismissed = proposals.filter((p) => p.status === "open" && refs.has(p.ref)).map((p) => api.dismissProposal(p.id, DONE_WITH_ITEM));
    run(Promise.all([...expand(ids).map((id) => api.itemDone(id)), ...dismissed]));
    setSelected(new Set());
    if (detail !== null && ids.includes(detail)) setDetail(null);
  };
  const snooze = (ids: number[], until: Date) => {
    run(Promise.all(expand(ids).map((id) => api.itemSnooze(id, until))));
    setSelected(new Set());
    if (detail !== null && ids.includes(detail)) setDetail(null);
  };
  const setRead = (ids: number[], seen: boolean) => run(api.itemsSeen(expand(ids), seen));
  const unsnooze = (item: ItemOut) => run(Promise.all(expand([item.id]).map((id) => api.itemUnsnooze(id))));
  const openDetail = (item: ItemOut) => {
    setDetail(item.id);
    if (item.unread) setRead([item.id], true);
  };
  const check = (item: ItemOut) =>
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(item.id)) next.delete(item.id);
      else next.add(item.id);
      return next;
    });
  const selectAll = (section: Section, on: boolean) =>
    setSelected((s) => {
      const next = new Set(s);
      for (const i of section.items) {
        if (on) next.add(i.id);
        else next.delete(i.id);
      }
      return next;
    });

  const handlers: RowHandlers = {
    onStartSession,
    onSnooze: (item, anchor) => setSnoozeFor({ ids: targets(item), anchor }),
    onDone: (item) => done(targets(item)),
    onToggleRead: (item) => setRead(targets(item), item.unread),
  };

  return (
    <Stack spacing={1.5}>
      <Tabs
        value={tab}
        onChange={(_e, next: InboxTab) => setTab(next)}
        aria-label="Kind of work"
        sx={{ borderBottom: 1, borderColor: "divider", minHeight: 40, "& .MuiTab-root": { minHeight: 40, textTransform: "none" } }}
      >
        {INBOX_TABS.map((t) => {
          const rows = open.leads.filter((i) => tabOf(i) === t.key);
          const fresh = rows.filter((i) => i.unread).length;
          return (
            <Tab
              key={t.key}
              value={t.key}
              label={
                <Stack direction="row" spacing={0.75} sx={{ alignItems: "center" }}>
                  <span>{t.label}</span>
                  <Typography
                    component="span"
                    variant="caption"
                    sx={{ color: "text.primary", position: "relative", display: "inline-flex", alignItems: "center", justifyContent: "center", width: 22, height: 22, borderRadius: "50%", bgcolor: "action.selected" }}>
                    {rows.length}
                    {fresh > 0 && (
                      <Box
                        component="span"
                        aria-label={`${fresh} new`}
                        title={`${fresh} new`}
                        sx={{ position: "absolute", top: -1, right: -1, width: 7, height: 7, borderRadius: "50%", bgcolor: "info.main" }}
                      />
                    )}
                  </Typography>
                </Stack>
              }
            />
          );
        })}
      </Tabs>
      <Stack
        direction="row"
        spacing={1}
        useFlexGap
        sx={{ alignItems: "center", flexWrap: "wrap" }}>
        <SearchField value={filter.q} onChange={(q) => setFilter({ ...filter, q })} label="Search the inbox" />
        <FilterSelect
          label="Project"
          value={filter.project}
          options={options.projects.map((p) => ({ value: p, label: p }))}
          onChange={(project) => setFilter({ ...filter, project })}
          anyLabel="All projects"
          minWidth={160}
        />
        {isFiltered(filter) && (
          <Button size="small" onClick={() => setFilter(NO_FILTER)}>
            Clear filters
          </Button>
        )}
      </Stack>

      {selected.size > 0 && (
        <Paper variant="outlined" sx={{ px: 2, py: 1 }}>
          <Stack
            direction="row"
            spacing={1}
            useFlexGap
            sx={{ alignItems: "center", flexWrap: "wrap" }}>
            <Typography variant="body2" sx={{ fontWeight: 600 }}>
              {selected.size} selected
            </Typography>
            <Button size="small" onClick={() => done([...selected])}>
              Done
            </Button>
            <Button size="small" onClick={(e) => setSnoozeFor({ ids: [...selected], anchor: e.currentTarget })}>
              Snooze
            </Button>
            <Button size="small" onClick={() => setRead([...selected], true)}>
              Mark read
            </Button>
            <Button size="small" onClick={() => setRead([...selected], false)}>
              Mark unread
            </Button>
            <Button size="small" color="inherit" onClick={() => setSelected(new Set())}>
              Clear selection
            </Button>
          </Stack>
        </Paper>
      )}

      <Box>
          <Paper variant="outlined" sx={{ overflow: "hidden" }}>
            <Table size="small">
              <TableHead>
                <InboxHead tab={tab} />
              </TableHead>
              {sections.length === 0 && (
                <TableBody>
                  <TableRow>
                    <TableCell colSpan={FIXED_CELLS + TAB_COLUMNS[tab].length} sx={{ py: 3, color: "text.secondary" }}>
                      {isFiltered(filter) ? (
                        <Stack
                          direction="row"
                          spacing={1}
                          useFlexGap
                          sx={{ alignItems: "center", flexWrap: "wrap" }}>
                          <span>{`No ${TAB_ITEMS[tab].items} match the search or filters.`}</span>
                          <Button size="small" onClick={() => setFilter(NO_FILTER)}>
                            Clear search and filters
                          </Button>
                        </Stack>
                      ) : (
                        TAB_ITEMS[tab].none
                      )}
                    </TableCell>
                  </TableRow>
                </TableBody>
              )}
              {sections.map((section) => (
                <TableBody key={section.key}>
                  <SectionHeader
                    section={section}
                    columns={FIXED_CELLS + TAB_COLUMNS[tab].length}
                    collapsed={collapsed[section.key] ?? false}
                    selected={selected}
                    onToggle={() => toggleSection(section.key)}
                    onSelectAll={(on) => selectAll(section, on)}
                  />
                  {!(collapsed[section.key] ?? false) &&
                    section.items.map((item) => (
                      <InboxRow
                        key={item.id}
                        item={item}
                        active={item.id === detail}
                        checked={selected.has(item.id)}
                        onOpen={openDetail}
                        onCheck={check}
                        onUnsnooze={unsnooze}
                        tab={tab}
                        linked={linkedItems(item, all)}
                        also={members.get(item.id)?.slice(1)}
                        decisions={proposalsOf(item).filter((p) => p.status === "open").length}
                        working={proposalsOf(item).filter((p) => p.status === "answered").length}
                        waiting={proposalsOf(item).filter((p) => p.status === "waiting").length}
                        {...handlers}
                      />
                    ))}
                </TableBody>
              ))}
            </Table>
          </Paper>
      </Box>

      {/* Details over the list; a click outside, Escape or the close button closes it. */}
      {/* Stays mounted under the session panel: that one slides over it, and closing it leaves this in place. */}
      {detailItem && (
        <InboxDetail item={detailItem} linked={linkedItems(detailItem, all)} proposals={proposalsOf(detailItem)} onClose={() => setDetail(null)} onUnsnooze={unsnooze} {...handlers} />
      )}

      <SnoozeMenu
        anchor={snoozeFor?.anchor ?? null}
        onClose={() => setSnoozeFor(null)}
        onPick={(until) => snoozeFor && snooze(snoozeFor.ids, until)}
      />

    </Stack>
  );
}
