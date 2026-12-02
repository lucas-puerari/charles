import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import { ScheduleDialog } from "@/components/ScheduleDialog";
import { AGENT, SCHEDULE, mockAgentsApi } from "@/test-utils/agents";
import { typeIn, wrap } from "@/test-utils/render";

afterEach(() => vi.restoreAllMocks());

describe("ScheduleDialog", () => {
  it("schedules an agent every few hours", async () => {
    const sent = mockAgentsApi();
    const onClose = vi.fn();
    wrap(<ScheduleDialog schedule={null} onClose={onClose} />);
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: /Agent/ }));
    fireEvent.click(await screen.findByRole("option", { name: "Nightly" }));
    typeIn(/^Interval/, "2");
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Unit/ }));
    fireEvent.click(await screen.findByRole("option", { name: "minutes" }));
    expect(
      screen.getByText("Between 5 minutes and 7 days"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Unit/ }));
    fireEvent.click(await screen.findByRole("option", { name: "hours" }));
    fireEvent.click(screen.getByRole("button", { name: "6 h" }));
    fireEvent.click(screen.getByRole("button", { name: "Every interval" })); // already chosen: stays
    expect(screen.getByText(/every 6 h/)).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Unit/ }));
    fireEvent.click(await screen.findByRole("option", { name: "hours" }));
    typeIn(/^Interval/, "2");
    fireEvent.click(screen.getByRole("switch", { name: "Active" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]).toEqual({
      method: "POST",
      url: "/api/schedules",
      body: {
        agent_id: 3,
        every_minutes: 120,
        daily_at: null,
        enabled: false,
        active_from: null,
        active_to: null,
        weekdays_only: false,
        change_command: null,
        max_run_minutes: null,
      },
    });
  });

  it("edits the daily time, and asks for an agent first when there is none", async () => {
    const sent = mockAgentsApi();
    const onClose = vi.fn();
    wrap(<ScheduleDialog schedule={SCHEDULE} onClose={onClose} />);
    expect(
      screen.getByRole("heading", { name: "Edit schedule of Nightly" }),
    ).toBeInTheDocument();
    typeIn(/^Time/, "03:15");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]).toMatchObject({
      method: "PUT",
      url: "/api/schedules/8",
      body: { daily_at: "03:15", every_minutes: null },
    });

    vi.restoreAllMocks();
    mockAgentsApi({ agents: [] });
    wrap(<ScheduleDialog schedule={null} onClose={() => {}} />);
    expect(
      await screen.findByText(/Create an agent first/),
    ).toBeInTheDocument();
  });

  it("keeps an interval to active hours on weekdays", async () => {
    const sent = mockAgentsApi();
    const onClose = vi.fn();
    wrap(<ScheduleDialog schedule={null} onClose={onClose} />);
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: /Agent/ }));
    fireEvent.click(await screen.findByRole("option", { name: "Nightly" }));
    fireEvent.click(screen.getByRole("button", { name: "15 min" }));
    expect(screen.queryByLabelText(/^From/)).toBeNull();
    fireEvent.click(screen.getByRole("switch", { name: "Only between set hours" }));
    expect(screen.getByLabelText(/^From/)).toHaveValue("07:00");
    typeIn(/^To/, "06:00");
    expect(screen.getByText("The start comes before the end, on the same day")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByText(/^Runs/)).toHaveTextContent("Runs Nightly …");
    typeIn(/^From/, "08:00");
    typeIn(/^To/, "19:00");
    fireEvent.click(screen.getByRole("switch", { name: "Weekdays only" }));
    expect(screen.getByText(/every 15 min · 08:00-19:00 · Mon-Fri/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]?.body).toMatchObject({ every_minutes: 15, active_from: "08:00", active_to: "19:00", weekdays_only: true });
  });

  it("drops the active hours of a schedule turned daily, and can turn them off", async () => {
    const sent = mockAgentsApi();
    const onClose = vi.fn();
    const windowed = { ...SCHEDULE, every_minutes: 30, daily_at: null, active_from: "07:00", active_to: "20:00" };
    wrap(<ScheduleDialog schedule={windowed} onClose={onClose} />);
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled(); // nothing changed yet
    fireEvent.click(screen.getByRole("switch", { name: "Only between set hours" }));
    expect(screen.queryByLabelText(/^From/)).toBeNull();
    fireEvent.click(screen.getByRole("switch", { name: "Only between set hours" }));
    fireEvent.click(screen.getByRole("button", { name: "Once a day" }));
    expect(screen.queryByRole("switch", { name: "Only between set hours" })).toBeNull();
    fireEvent.click(screen.getByRole("switch", { name: "Weekdays only" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]?.body).toMatchObject({
      every_minutes: null,
      daily_at: "09:00",
      active_from: null,
      active_to: null,
      weekdays_only: true,
    });
  });

  it("runs only when a command's output changes, and says when a time was skipped", async () => {
    const sent = mockAgentsApi();
    const onClose = vi.fn();
    const skipped = { ...SCHEDULE, fired_at: "2026-11-17T09:00:00Z", skipped_at: "2026-11-17T10:35:00Z" };
    wrap(<ScheduleDialog schedule={skipped} onClose={onClose} />);
    expect(screen.getByText(/^Last skipped \d\d:\d\d: nothing changed$/)).toBeInTheDocument();
    expect(screen.getByText(/At least one run every 2 hours/)).toBeInTheDocument();
    typeIn(/^Run only when this command's output changes/, "glab api mrs");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]?.body).toMatchObject({ change_command: "glab api mrs" });
  });

  it("limits how long a run may take, and refuses a limit out of range", async () => {
    const sent = mockAgentsApi();
    const onClose = vi.fn();
    wrap(<ScheduleDialog schedule={SCHEDULE} onClose={onClose} />);
    typeIn(/^Longest run/, "2");
    expect(screen.getByText("5 to 1440 minutes, or empty for no limit")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    typeIn(/^Longest run/, "90");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(sent[0]?.body).toMatchObject({ max_run_minutes: 90 });
  });

  it("clears the limit back to none", () => {
    mockAgentsApi();
    wrap(<ScheduleDialog schedule={{ ...SCHEDULE, max_run_minutes: 60 }} onClose={() => {}} />);
    typeIn(/^Longest run/, "");
    expect(screen.getByLabelText(/^Longest run/)).toHaveValue(null);
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("clears the command back to none", () => {
    mockAgentsApi();
    wrap(<ScheduleDialog schedule={{ ...SCHEDULE, change_command: "git log -1" }} onClose={() => {}} />);
    expect(screen.queryByText(/Last skipped/)).toBeNull();
    typeIn(/^Run only when this command's output changes/, "");
    expect(screen.getByLabelText(/^Run only when this command's output changes/)).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("switches between interval and daily time", async () => {
    mockAgentsApi();
    wrap(<ScheduleDialog schedule={null} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Once a day" }));
    fireEvent.click(screen.getByRole("button", { name: "18:00" }));
    expect(screen.getByLabelText(/^Time/)).toHaveValue("18:00");
    typeIn(/^Time/, "");
    expect(screen.getByText("A time of day, HH:MM")).toBeInTheDocument();
  });

  it("shows the setup of the chosen agent: prompt, CLI, model and effort", async () => {
    mockAgentsApi({ agents: [AGENT, { ...AGENT, id: 4, name: "Tuned", model: "anthropic/claude-opus-5-5", effort: "high" }] });
    wrap(<ScheduleDialog schedule={null} onClose={() => {}} />);
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: /Agent/ }));
    fireEvent.click(await screen.findByRole("option", { name: "Nightly" }));
    const setup = () => within(screen.getByLabelText("Agent setup"));
    expect(setup().getByText("Default model")).toBeInTheDocument();
    expect(setup().getByText("Default effort")).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("combobox", { name: /Agent/ }));
    fireEvent.click(await screen.findByRole("option", { name: "Tuned" }));
    expect(setup().getByRole("link", { name: "Open prompt Deps" })).toHaveAttribute("href", "/prompts?id=5");
    expect(setup().getByText("claude")).toBeInTheDocument();
    expect(setup().getByText("Opus 5.5")).toBeInTheDocument();
    expect(setup().getByText("Effort high")).toBeInTheDocument();
  });

  it("runs the saved schedule now from its panel; a new one has nothing to run yet", async () => {
    const sent = mockAgentsApi();
    const { unmount } = wrap(<ScheduleDialog schedule={null} onClose={() => {}} />);
    expect(screen.queryByRole("button", { name: "Run now" })).toBeNull();
    unmount();
    wrap(<ScheduleDialog schedule={SCHEDULE} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Run now" }));
    await waitFor(() => expect(sent).toContainEqual({ method: "POST", url: `/api/schedules/${SCHEDULE.id}/run`, body: null }));
    expect(await screen.findByText(`Run of ${SCHEDULE.agent_name} queued: it shows up in Sessions`)).toBeInTheDocument();
  });
});

