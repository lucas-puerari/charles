import { fireEvent, render, screen, within } from "@testing-library/react";

import type { SessionOut } from "@/lib/api";

import { SessionsTable, StatusChip } from "@/components/SessionsTable";
import { SCHEDULE } from "@/test-utils/agents";
import { session } from "@/test-utils/sessions";

describe("SessionsTable", () => {
  it("shows the empty text", () => {
    render(<SessionsTable sessions={[]} items="sessions" empty="Nothing running." />);
    expect(screen.getByText("Nothing running.")).toBeInTheDocument();
  });

  it("lists sessions and copies the resume command", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(
      <SessionsTable
        items="sessions" empty=""
        now={new Date("2026-11-17T12:00:00Z")}
        sessions={[
          session(),
          session({
            id: 2,
            origin: "charles",
            source: "internal",
            trigger: "automatic",
            title: null,
            resume_command: null,
            controllable: false,
            online: false,
            status: "ended",
            activity: "offline",
          }),
        ]}
      />,
    );
    expect(screen.getByText("Needs you")).toBeInTheDocument();
    expect(screen.getAllByText("Opus 5.5")).toHaveLength(2);
    expect(screen.getByText("Offline")).toBeInTheDocument();
    expect(screen.getByText("Internal")).toBeInTheDocument(); // started by Charles
    expect(screen.getAllByText("30m ago")).toHaveLength(2);
    fireEvent.click(
      screen.getByRole("button", { name: "Copy resume command" }),
    );
    expect(writeText).toHaveBeenCalledWith("cd /w && pi --session abc");
    expect(
      await screen.findByLabelText("Copy resume command"),
    ).toBeInTheDocument();
  });

  it("shows how long each session ran, first to last activity", () => {
    render(
      <SessionsTable
        items="sessions" empty=""
        sessions={[
          session({ id: 1, started_at: "2026-11-17T10:00:00Z", last_event_at: "2026-11-17T11:25:00Z" }),
          session({ id: 2, started_at: null }),
        ]}
      />,
    );
    expect(screen.getByRole("columnheader", { name: /Duration/ })).toBeInTheDocument();
    expect(screen.getByText("1h 25m")).toBeInTheDocument();
    const durations = screen.getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell")[8]!.textContent);
    expect(durations.sort()).toEqual(["-", "1h 25m"]); // never started: no duration
  });

  it("shows trigger and source in separate sortable columns", () => {
    render(
      <SessionsTable
        items="sessions" empty=""
        sessions={[
          session({ id: 1, title: "Manual session" }),
          session({ id: 2, title: "Automatic session", trigger: "automatic", source: "internal" }),
        ]}
      />,
    );
    expect(screen.queryByRole("columnheader", { name: "Started" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Trigger" }));
    expect(screen.getAllByRole("row")[1]).toHaveTextContent("Automatic session");
    fireEvent.click(screen.getByRole("button", { name: "Source" }));
    expect(screen.getAllByRole("row")[1]).toHaveTextContent("Manual session");
  });

  it("gives working and your turn different colors", () => {
    const { unmount } = render(
      <StatusChip status="running" activity="online" />,
    );
    const working = screen
      .getByText("Working")
      .closest(".MuiChip-root")?.className;
    unmount();
    render(<StatusChip status="idle" activity="online" />);
    const yourTurn = screen
      .getByText("Your turn")
      .closest(".MuiChip-root")?.className;
    expect(working).toContain("colorInfo");
    expect(yourTurn).toContain("colorSuccess");
  });

  it("labels every state", () => {
    const cases: [string, SessionOut["activity"], string][] = [
      ["running", "online", "Working"],
      ["idle", "online", "Your turn"],
      ["error", "online", "Error"],
      ["custom", "online", "custom"],
      ["idle", "offline", "Offline"],
    ];
    for (const [status, activity, label] of cases) {
      const { unmount } = render(
        <StatusChip status={status} activity={activity} />,
      );
      expect(screen.getByText(label)).toBeInTheDocument();
      unmount();
    }
  });

  describe("searchable", () => {
    // Fix login: pi, waiting. Untitled: claude, offline, no project/model, from a schedule. Docs: claude, an unknown status.
    const fix = session({ started_at: "2026-11-17T11:00:00Z" }); // 30m
    const untitled = session({ id: 2, started_at: "2026-11-17T10:59:00Z", cli: "claude", project_dir: null, title: null, model: null, status: "running", activity: "offline", turns: 9, last_event_at: "2026-11-17T11:00:00Z", trigger: "automatic", source: "internal", schedule_id: SCHEDULE.id, resume_command: null });
    const docs = session({ id: 3, cli: "claude", project_dir: "/w/other", title: "Docs", model: "gpt-5", status: "custom", turns: 1, started_at: "2026-11-17T09:00:00Z", last_event_at: "2026-11-17T10:00:00Z" });
    const titles = () =>
      within(screen.getByRole("table"))
        .getAllByRole("row")
        .slice(1)
        .map((r) => within(r).getAllByRole("cell")[4]!.textContent);
    const pick = async (filter: RegExp, option: string) => {
      fireEvent.mouseDown(screen.getByRole("combobox", { name: filter }));
      fireEvent.click(await screen.findByRole("option", { name: option }));
    };

    it("starts with the latest activity first and sorts by every column", () => {
      render(<SessionsTable items="sessions" empty="" searchable sessions={[fix, untitled, docs]} />);
      expect(titles()).toEqual(["Fix login", "Untitled session", "Docs"]);
      const sortBy = (header: string) => fireEvent.click(screen.getByRole("button", { name: header }));
      sortBy("Status");
      expect(titles()).toEqual(["Docs", "Fix login", "Untitled session"]); // "custom", "Needs you", offline last
      sortBy("CLI");
      expect(titles()).toEqual(["Untitled session", "Docs", "Fix login"]);
      sortBy("Model");
      expect(titles()).toEqual(["Untitled session", "Docs", "Fix login"]); // "Untitled session", "gpt-5", "Opus 5.5"
      sortBy("Project");
      expect(titles()).toEqual(["Untitled session", "Fix login", "Docs"]); // "Untitled session", "acme/v2", "w/other"
      sortBy("Turns");
      expect(titles()).toEqual(["Docs", "Fix login", "Untitled session"]);
      sortBy("Duration");
      expect(titles()).toEqual(["Untitled session", "Fix login", "Docs"]); // 1m, 30m, 1h
      expect(screen.getByTitle("/w/other")).toHaveTextContent("w/other");
      expect(screen.getByTitle("gpt-5")).toHaveTextContent("gpt-5");
    });

    it("searches title, project, cli and model, and filters by every property", async () => {
      render(<SessionsTable items="sessions" empty="" searchable schedules={[SCHEDULE]} sessions={[fix, untitled, docs]} />);
      const search = screen.getByRole("textbox", { name: "Search" });
      fireEvent.change(search, { target: { value: "gpt" } });
      expect(titles()).toEqual(["Docs"]);
      fireEvent.change(search, { target: { value: "acme pi" } });
      expect(titles()).toEqual(["Fix login"]);
      fireEvent.click(screen.getByRole("button", { name: "Clear" }));

      await pick(/CLI/, "claude");
      expect(titles()).toEqual(["Untitled session", "Docs"]);
      fireEvent.click(screen.getByRole("button", { name: "Clear" }));
      await pick(/Project/, "w/other");
      expect(titles()).toEqual(["Docs"]);
      fireEvent.click(screen.getByRole("button", { name: "Clear" }));
      await pick(/Schedule/, "Nightly · Daily at 02:00");
      expect(titles()).toEqual(["Untitled session"]);
      fireEvent.click(screen.getByRole("button", { name: "Clear" }));
      await pick(/Trigger/, "Automatic");
      expect(titles()).toEqual(["Untitled session"]);
      await pick(/Trigger/, "Manual");
      expect(titles()).toEqual(["Fix login", "Docs"]);
      fireEvent.click(screen.getByRole("button", { name: "Clear" }));
      await pick(/Source/, "Internal");
      expect(titles()).toEqual(["Untitled session"]);
    });

    it("has no schedule filter without schedules, starts from the given filters and opens a row", () => {
      const onOpen = vi.fn();
      render(<SessionsTable items="sessions" empty="" searchable sessions={[fix, untitled, docs]} initialFilters={{ cli: "claude" }} onOpen={onOpen} openId={3} />);
      expect(screen.queryByRole("combobox", { name: /Schedule/ })).toBeNull();
      expect(titles()).toEqual(["Untitled session", "Docs"]);
      expect(screen.getByText("Docs").closest("tr")).toHaveClass("Mui-selected");
      fireEvent.click(screen.getByText("Docs"));
      expect(onOpen).toHaveBeenCalledWith(docs);
    });

    it("filters by repository, a run's worktree counting as its repo", async () => {
      const run = session({ id: 4, project_dir: "/w/other/.charles/worktrees/run-9", title: "Run in a worktree" });
      render(<SessionsTable items="sessions" empty="" searchable sessions={[fix, docs, run]} />);
      fireEvent.mouseDown(screen.getByRole("combobox", { name: /Project/ }));
      expect((await screen.findAllByRole("option")).map((o) => o.textContent)).toEqual(["Any", "acme/v2", "w/other"]);
      fireEvent.click(screen.getByRole("option", { name: "w/other" }));
      expect(titles()).toEqual(["Run in a worktree", "Docs"]); // latest activity first
    });

        it("has no search box or filters when not searchable", () => {
      render(<SessionsTable items="sessions" empty="" sessions={[fix]} />);
      expect(screen.queryByRole("textbox", { name: "Search" })).toBeNull();
      expect(screen.queryByRole("combobox")).toBeNull();
    });
  });
});
