import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { ScheduleOut } from "@/lib/api";

import { SchedulesTable } from "@/components/SchedulesTable";
import { SCHEDULE } from "@/test-utils/agents";
import { mockFetch } from "@/test-utils/fetch";
import { inApp, testClient, wrap } from "@/test-utils/render";

afterEach(() => vi.restoreAllMocks());

describe("SchedulesTable", () => {
  it("shows the active hours and days next to the timing", () => {
    const windowed: ScheduleOut = {
      ...SCHEDULE,
      every_minutes: 15,
      daily_at: null,
      active_from: "07:00",
      active_to: "20:00",
      weekdays_only: true,
    };
    wrap(<SchedulesTable schedules={[windowed]} onEdit={vi.fn()} onDelete={vi.fn()} onToggle={vi.fn()} />);
    expect(screen.getByText("Every 15 min · 07:00-20:00 · Mon-Fri")).toBeInTheDocument();
  });

  it("says when a time was last skipped because nothing changed", () => {
    const skipped: ScheduleOut = { ...SCHEDULE, fired_at: "2026-11-17T09:00:00Z", skipped_at: "2026-11-17T10:35:00Z" };
    const ran: ScheduleOut = { ...SCHEDULE, id: 9, fired_at: "2026-11-17T11:00:00Z", skipped_at: "2026-11-17T10:35:00Z" };
    wrap(<SchedulesTable schedules={[skipped, ran]} onEdit={vi.fn()} onDelete={vi.fn()} onToggle={vi.fn()} />);
    expect(screen.getAllByText(/^Last skipped \d\d:\d\d: nothing changed$/)).toHaveLength(1);
  });

  it("lists schedules with timing, next and last run", () => {
    const now = new Date("2026-11-17T10:00:00Z");
    const onEdit = vi.fn();
    const onDelete = vi.fn();
    const onToggle = vi.fn();
    const run = {
      id: 1,
      cli: "claude",
      session_id: null,
      agent_id: 3,
      prompt_id: 5,
      prompt_version: 1,
      created_at: "2026-11-17T09:00:00Z",
      finished_at: null,
      result: null,
    };
    const rows: ScheduleOut[] = [
      SCHEDULE,
      {
        ...SCHEDULE,
        id: 9,
        every_minutes: 30,
        daily_at: null,
        enabled: false,
        last_run: { ...run, status: "failed" },
        runs: 4,
        failed_runs: 1,
      },
    ];
    const { unmount } = wrap(
      <SchedulesTable
        schedules={rows}
        now={now}
        onEdit={onEdit}
        onDelete={onDelete}
        onToggle={onToggle}
      />,
    );
    expect(screen.getByText("Daily at 02:00")).toBeInTheDocument();
    expect(screen.getByText("in 2h")).toBeInTheDocument(); // a paused schedule has no next run
    expect(screen.getByText("Not run yet")).toBeInTheDocument();
    expect(screen.getByText("Every 30 min")).toBeInTheDocument();
    // The switch turns a schedule on or off without opening it.
    const switches = screen.getAllByRole("switch", { name: "Schedule of Nightly active" });
    expect(switches.map((s) => (s as HTMLInputElement).checked)).toEqual([true, false]);
    fireEvent.click(switches[1]!);
    expect(onToggle).toHaveBeenCalledWith(rows[1], true);
    expect(onEdit).not.toHaveBeenCalled();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getByText("1h ago")).toBeInTheDocument();
    expect(screen.queryByText("1 failed")).toBeNull(); // the last run says it failed; no count on the row
    expect(screen.getAllByRole("link", { name: "Open agent Nightly" })[0]!).toHaveAttribute("href", "/agents?agent=3");
    // The run count links to the sessions of that schedule's runs.
    expect(screen.getByRole("link", { name: "4 runs: see their sessions" })).toHaveAttribute(
      "href",
      "/sessions?schedule=9",
    );
    fireEvent.click(
      screen.getAllByRole("button", { name: "Edit schedule of Nightly" })[0]!,
    );
    fireEvent.click(
      screen.getAllByRole("button", { name: "Delete schedule of Nightly" })[1]!,
    );
    expect(onEdit).toHaveBeenCalledWith(rows[0]);
    fireEvent.click(screen.getByText("Every 30 min")); // the row itself opens the schedule
    expect(onEdit).toHaveBeenLastCalledWith(rows[1]);
    onEdit.mockClear();
    fireEvent.click(screen.getAllByRole("link", { name: "Open agent Nightly" })[0]!); // a chip does not
    expect(onEdit).not.toHaveBeenCalled();
    expect(onDelete).toHaveBeenCalledWith(rows[1]);
    unmount();
    wrap(
      <SchedulesTable schedules={[]} onEdit={onEdit} onDelete={onDelete} onToggle={onToggle} />,
    );
    expect(screen.getByText("No schedules yet.")).toBeInTheDocument();
    expect(screen.getAllByRole("columnheader").length).toBeGreaterThan(1);
  });

  describe("sorting, searching and filtering", () => {
    const now = new Date("2026-11-17T10:00:00Z");
    const ran = (status: "done" | "failed", finished_at: string | null) => ({
      id: 1,
      cli: "claude",
      status,
      session_id: null,
      agent_id: 3,
      prompt_id: 5,
      prompt_version: 1,
      created_at: "2026-11-17T08:00:00Z",
      finished_at,
      result: null,
    });
    // Nightly: daily, on, never run. Backup: every 30 min, paused, failed. Cleanup: no timing, on, done.
    const nightly = SCHEDULE;
    const backup: ScheduleOut = { ...SCHEDULE, id: 9, agent_id: 4, agent_name: "Backup", every_minutes: 30, daily_at: null, enabled: false, last_run: ran("failed", "2026-11-17T09:30:00Z"), runs: 4 };
    const cleanup: ScheduleOut = { ...SCHEDULE, id: 10, agent_id: 5, agent_name: "Cleanup", every_minutes: null, daily_at: null, next_run_at: null, last_run: ran("done", null), runs: 1 };
    const names = () =>
      within(screen.getByRole("table"))
        .getAllByRole("row")
        .slice(1)
        .map((r) => within(r).getAllByRole("cell")[0]!.textContent);
    const show = (toggling?: number) =>
      wrap(<SchedulesTable schedules={[nightly, backup, cleanup]} now={now} onEdit={vi.fn()} onDelete={vi.fn()} onToggle={vi.fn()} toggling={toggling} />);

    it("keeps the order it gets until you sort, so switching one off never moves it, and sorts by every column", () => {
      const client = testClient();
      const { rerender } = wrap(<SchedulesTable schedules={[nightly, backup, cleanup]} now={now} onEdit={vi.fn()} onDelete={vi.fn()} onToggle={vi.fn()} />, client);
      expect(names()).toEqual(["Nightly", "Backup", "Cleanup"]);
      const off = { ...nightly, enabled: false, next_run_at: null };
      rerender(inApp(<SchedulesTable schedules={[off, backup, cleanup]} now={now} onEdit={vi.fn()} onDelete={vi.fn()} onToggle={vi.fn()} />, client));
      expect(names()).toEqual(["Nightly", "Backup", "Cleanup"]);
      rerender(inApp(<SchedulesTable schedules={[nightly, backup, cleanup]} now={now} onEdit={vi.fn()} onDelete={vi.fn()} onToggle={vi.fn()} />, client));
      expect(screen.getAllByTitle(SCHEDULE.next_run_at!).map((e) => e.textContent)).toEqual(["in 2h", "-"]); // paused: no next run
      const sortBy = (header: string) => fireEvent.click(screen.getByRole("button", { name: header }));
      sortBy("Agent");
      expect(names()).toEqual(["Backup", "Cleanup", "Nightly"]);
      sortBy("Next run");
      expect(names()).toEqual(["Nightly", "Backup", "Cleanup"]); // the ones without a next run last
      sortBy("State");
      expect(names()).toEqual(["Nightly", "Cleanup", "Backup"]); // active first
      sortBy("When");
      expect(names()).toEqual(["Backup", "Nightly", "Cleanup"]); // 30 min, a day, no timing
      sortBy("Runs");
      expect(names()).toEqual(["Nightly", "Cleanup", "Backup"]);
      sortBy("Last result");
      expect(names()).toEqual(["Cleanup", "Backup", "Nightly"]); // done, failed, never run
      sortBy("Last run");
      expect(names()).toEqual(["Cleanup", "Backup", "Nightly"]); // 08:00 (started, not finished), 09:30, never
      expect(screen.getByText("2h ago")).toBeInTheDocument();
      expect(screen.getByText("Done")).toBeInTheDocument();
    });

    it("searches by agent and timing, and filters by agent and state", async () => {
      show();
      const pick = async (filter: RegExp, option: string) => {
        fireEvent.mouseDown(screen.getByRole("combobox", { name: filter }));
        fireEvent.click(await screen.findByRole("option", { name: option }));
      };
      fireEvent.change(screen.getByRole("textbox", { name: "Search" }), { target: { value: "every 30" } });
      expect(names()).toEqual(["Backup"]);
      fireEvent.click(screen.getByRole("button", { name: "Clear" }));
      await pick(/Agent/, "Cleanup");
      expect(names()).toEqual(["Cleanup"]);
      fireEvent.click(screen.getByRole("button", { name: "Clear" }));
      await pick(/State/, "Active");
      expect(names()).toEqual(["Nightly", "Cleanup"]);
      await pick(/State/, "Paused");
      expect(names()).toEqual(["Backup"]);
      await pick(/State/, "Last run failed");
      expect(names()).toEqual(["Backup"]);
    });

    it("opens the last run's session from its chip without opening the schedule", () => {
      const onEdit = vi.fn();
      const ranOnce: ScheduleOut = { ...SCHEDULE, last_run: { ...ran("done", "2026-11-17T09:00:00Z"), session_id: 42 } };
      wrap(<SchedulesTable schedules={[ranOnce]} now={new Date("2026-11-17T10:00:00Z")} onEdit={onEdit} onDelete={vi.fn()} onToggle={vi.fn()} />);
      const chip = screen.getByRole("link", { name: "Last run done: open its session" });
      expect(chip).toHaveAttribute("href", expect.stringContaining("session=42"));
      fireEvent.click(chip);
      expect(onEdit).not.toHaveBeenCalled();
    });

    it("holds the switch of the schedule being saved", () => {
      show(9);
      const [nightlySwitch, backupSwitch] = [screen.getByRole("switch", { name: "Schedule of Nightly active" }), screen.getByRole("switch", { name: "Schedule of Backup active" })];
      expect(backupSwitch).toBeDisabled();
      expect(nightlySwitch).toBeEnabled();
    });
  });

  it("runs a schedule now from its row, without opening it, and says so", async () => {
    const calls = mockFetch(() => SCHEDULE);
    const onEdit = vi.fn();
    wrap(<SchedulesTable schedules={[SCHEDULE]} onEdit={onEdit} onDelete={vi.fn()} onToggle={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: `Run ${SCHEDULE.agent_name} now` }));
    await waitFor(() => expect(calls).toEqual([{ method: "POST", url: `/api/schedules/${SCHEDULE.id}/run`, body: undefined }]));
    expect(await screen.findByText(`Run of ${SCHEDULE.agent_name} queued: it shows up in Sessions`)).toBeInTheDocument();
    expect(onEdit).not.toHaveBeenCalled();
  });

  it("does not run a schedule whose last run is still going", () => {
    mockFetch();
    const going = { ...SCHEDULE, last_run: { id: 1, cli: "claude", session_id: null, agent_id: 3, prompt_id: null, prompt_version: null, created_at: "", finished_at: null, result: null, status: "running" as const } };
    wrap(<SchedulesTable schedules={[going]} onEdit={vi.fn()} onDelete={vi.fn()} onToggle={vi.fn()} />);
    expect(screen.getByRole("button", { name: `Run ${SCHEDULE.agent_name} now` })).toBeDisabled();
  });

  it("shows why a run could not start", async () => {
    mockFetch(() => new Response(JSON.stringify({ detail: "Cannot run it now: no workspace folder is set up" }), { status: 400 }));
    wrap(<SchedulesTable schedules={[SCHEDULE]} onEdit={vi.fn()} onDelete={vi.fn()} onToggle={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: `Run ${SCHEDULE.agent_name} now` }));
    expect(await screen.findByText("Cannot run it now: no workspace folder is set up")).toBeInTheDocument();
  });
});
