import { fireEvent, screen, waitFor, within } from "@testing-library/react";

import type { ScheduleOut } from "@/lib/api";
import { AGENT, SCHEDULE } from "@/test-utils/agents";
import { mockFetch } from "@/test-utils/fetch";
import { wrap } from "@/test-utils/render";

import SchedulePage from "./page";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

/** A schedules API whose writes answer with ``write`` (a JSON body, or a Response for errors and pending saves). */
function mockSchedulesApi(write: (url: string, init?: RequestInit) => unknown = () => SCHEDULE, schedules: ScheduleOut[] = [SCHEDULE]) {
  return mockFetch((url, init) => {
    if ((init?.method ?? "GET") !== "GET") return write(url, init);
    if (url === "/api/schedules") return schedules;
    if (url === "/api/agents") return [AGENT];
    return [];
  });
}

const switchOf = () => screen.getByRole("switch", { name: "Schedule of Nightly active" });

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Schedule page", () => {
  it("pauses a schedule from its row, sending it back whole, and refreshes the list", async () => {
    const calls = mockSchedulesApi(undefined, [{ ...SCHEDULE, weekdays_only: true, change_command: "glab api mrs" }]);
    // mockFetch answers at once: hold the save until the test lets it go, to see the switch wait for it.
    let finish: () => void = () => undefined;
    const answer = vi.mocked(globalThis.fetch).getMockImplementation()!;
    vi.mocked(globalThis.fetch).mockImplementation(async (input, init) => {
      if (init?.method === "PUT") await new Promise<void>((resolve) => (finish = resolve));
      return answer(input, init);
    });
    wrap(<SchedulePage />);
    fireEvent.click(await screen.findByRole("switch", { name: "Schedule of Nightly active" }));
    await waitFor(() => expect(switchOf()).toBeDisabled());
    const listed = calls.filter((c) => c.url === "/api/schedules").length;
    finish();
    await waitFor(() => expect(switchOf()).toBeEnabled());
    expect(calls.filter((c) => c.method === "PUT")).toEqual([
      { method: "PUT", url: "/api/schedules/8", body: {
        agent_id: 3, every_minutes: null, daily_at: "02:00", enabled: false, active_from: null, active_to: null, weekdays_only: true,
        change_command: "glab api mrs", max_run_minutes: null,
      } },
    ]);
    await waitFor(() => expect(calls.filter((c) => c.url === "/api/schedules").length).toBe(listed + 1));
    expect(await screen.findByText("Schedule turned off")).toBeInTheDocument();
  });

  it("says a paused schedule is on again", async () => {
    mockSchedulesApi(undefined, [{ ...SCHEDULE, enabled: false }]);
    wrap(<SchedulePage />);
    fireEvent.click(await screen.findByRole("switch", { name: "Schedule of Nightly active" }));
    expect(await screen.findByText("Schedule turned on")).toBeInTheDocument();
  });

  it("shows why a switch could not be saved", async () => {
    mockSchedulesApi(() => json({ detail: "Agent was deleted" }, 409));
    wrap(<SchedulePage />);
    fireEvent.click(await screen.findByRole("switch", { name: "Schedule of Nightly active" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Agent was deleted");
  });

  it("shows why the schedules could not be loaded", async () => {
    mockFetch(() => json({ detail: "Database locked" }, 500));
    wrap(<SchedulePage />);
    expect(await screen.findByText("Database locked")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("opens a new schedule and an existing one in the panel, and closes it", async () => {
    mockSchedulesApi();
    wrap(<SchedulePage />);
    await screen.findByRole("switch", { name: "Schedule of Nightly active" });
    fireEvent.click(screen.getByRole("button", { name: "New schedule" }));
    expect(await screen.findByText("Pick the agent to run")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByText("Pick the agent to run")).toBeNull());

    fireEvent.click(screen.getByRole("button", { name: "Edit schedule of Nightly" }));
    expect(await screen.findByText("Edit schedule of Nightly")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByText("Edit schedule of Nightly")).toBeNull());
  });

  it("deletes a schedule after confirming, and can be cancelled", async () => {
    const calls = mockSchedulesApi(() => new Response(null, { status: 204 }));
    wrap(<SchedulePage />);
    fireEvent.click(await screen.findByRole("button", { name: "Delete schedule of Nightly" }));
    const dialog = screen.getByRole("dialog", { name: "Delete the schedule of Nightly?" });
    expect(dialog).toHaveTextContent("It stops running.");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Delete schedule of Nightly" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(calls.filter((c) => c.method === "DELETE")).toEqual([{ method: "DELETE", url: "/api/schedules/8", body: undefined }]);
  });
});
