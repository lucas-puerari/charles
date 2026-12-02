"""Schedule aggregate: timing rules, definition, firing and moving on."""

from datetime import UTC
from datetime import datetime
from datetime import timedelta
import logging

import pytest

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.core.exceptions import NotFoundError
from charles.modules.schedules.domain import model as schedules
from charles.modules.schedules.domain.events import ScheduleFired
from charles.modules.schedules.domain.model import AgentRun
from charles.modules.schedules.domain.model import Schedule

T0 = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)
AGENT = AgentRun(
    agent_id=3,
    name="Triage",
    cli="pi",
    model="m",
    effort="high",
    allowed_tools=("Bash(git:*)",),
    prompt="Triage the issues",
    prompt_id=7,
    prompt_version=2,
)


def local(day: int, hour: int, minute: int = 0) -> datetime:
    """A local wall-clock time in February 2026 (2 Feb is a Monday; no daylight saving change), in UTC."""
    return datetime(2026, 2, day, hour, minute).astimezone(UTC)


def fire(schedule: Schedule, *, at=T0, busy=False, agent=AGENT, folders=("/a", "/b"), docs=None, **change) -> bool:
    return schedule.fire(at=at, busy=busy, agent=agent, workspace_folders=folders, docs_page=docs, **change)


def stored(**kw) -> Schedule:
    schedule = Schedule(**({"agent_id": 3, "every_minutes": 60, "created_at": T0, "updated_at": T0} | kw))
    schedule.id = 9
    return schedule


class TestTiming:
    def test_parse_daily(self):
        assert schedules.parse_daily("07:05").hour == 7
        for bad in ("7:05", "24:00", "12:60", "noon"):
            with pytest.raises(DomainValidationError):
                schedules.parse_daily(bad)

    def test_validate(self):
        schedules.validate(60, None)
        schedules.validate(None, "09:00")
        for both_or_neither in ((60, "09:00"), (None, None)):
            with pytest.raises(DomainValidationError, match="either"):
                schedules.validate(*both_or_neither)
        for minutes in (4, 7 * 24 * 60 + 1):
            with pytest.raises(DomainValidationError, match="between"):
                schedules.validate(minutes, None)

    def test_interval_keeps_rhythm_and_skips_missed_times(self):
        s = stored(every_minutes=60)
        assert s.next_run(T0) == T0 + timedelta(hours=1)
        assert s.next_run(T0 + timedelta(hours=3, minutes=30), anchor=T0) == T0 + timedelta(hours=4)

    def test_daily_is_local_wall_clock(self):
        s = stored(every_minutes=None, daily_at="09:30")
        first = s.next_run(T0)
        assert first is not None
        assert first > T0
        local = first.astimezone()
        assert (local.hour, local.minute) == (9, 30)
        second = s.next_run(first)
        assert second is not None
        assert second.astimezone().date() == local.date() + timedelta(days=1)

    def test_paused(self):
        assert stored(enabled=False).next_run(T0) is None


class TestActiveHours:
    def test_validate(self):
        schedules.validate(60, None, "07:00", "20:00")
        with pytest.raises(DomainValidationError, match="only to an interval"):
            schedules.validate(None, "09:00", "07:00", "20:00")
        for half in (("07:00", None), (None, "20:00")):
            with pytest.raises(DomainValidationError, match="both"):
                schedules.validate(60, None, *half)
        for wrong_order in (("20:00", "07:00"), ("07:00", "07:00")):  # no overnight window
            with pytest.raises(DomainValidationError, match="start before"):
                schedules.validate(60, None, *wrong_order)
        with pytest.raises(DomainValidationError, match="Start of active hours must be HH:MM"):
            schedules.validate(60, None, "7:00", "20:00")
        with pytest.raises(DomainValidationError, match="End of active hours must be HH:MM"):
            schedules.validate(60, None, "07:00", "24:00")

    def test_a_time_inside_the_window_stays_and_its_start_is_inside(self):
        s = stored(every_minutes=15, active_from="07:00", active_to="20:00")
        assert s.next_run(local(2, 19, 30)) == local(2, 19, 45)
        assert s.next_run(local(2, 6, 45)) == local(2, 7, 0)

    def test_its_end_is_closed_so_the_time_moves_to_the_next_opening(self):
        s = stored(every_minutes=15, active_from="07:00", active_to="20:00")
        assert s.next_run(local(2, 19, 45)) == local(3, 7, 0)
        assert s.next_run(local(3, 2, 0), anchor=local(2, 19, 45)) == local(3, 7, 0)

    def test_the_rhythm_restarts_when_the_window_opens(self):
        s = stored(every_minutes=25, active_from="07:00", active_to="20:00", next_run_at=local(2, 19, 40))
        s.advance(local(2, 19, 40))
        assert s.next_run_at == local(3, 7, 0)
        s.advance(local(3, 7, 1))
        assert s.next_run_at == local(3, 7, 25)

    def test_an_interval_skips_the_weekend(self):
        s = stored(every_minutes=15, active_from="07:00", active_to="20:00", weekdays_only=True)
        assert s.next_run(local(6, 19, 45)) == local(9, 7, 0)  # Friday evening: Monday morning
        assert s.next_run(local(7, 10, 0)) == local(9, 7, 0)
        whole_days = stored(every_minutes=60, weekdays_only=True)
        assert whole_days.next_run(local(6, 23, 30)) == local(9, 0, 0)
        assert whole_days.next_run(local(5, 10, 0)) == local(5, 11, 0)

    def test_a_daily_time_skips_the_weekend_at_the_same_time(self):
        s = stored(every_minutes=None, daily_at="09:30", weekdays_only=True)
        assert s.next_run(local(6, 9, 0)) == local(6, 9, 30)
        assert s.next_run(local(6, 10, 0)) == local(9, 9, 30)
        assert stored(every_minutes=None, daily_at="09:30").next_run(local(6, 10, 0)) == local(7, 9, 30)

    def test_define_keeps_them_and_refuses_a_window_on_a_daily_time(self):
        s = Schedule.create(
            agent_id=3,
            every_minutes=15,
            daily_at=None,
            enabled=True,
            at=local(2, 20, 0),
            agent_exists=True,
            active_from="07:00",
            active_to="20:00",
            weekdays_only=True,
        )
        assert (s.active_from, s.active_to, s.weekdays_only, s.next_run_at) == ("07:00", "20:00", True, local(3, 7, 0))
        with pytest.raises(DomainValidationError, match="only to an interval"):
            s.define(
                agent_id=3,
                every_minutes=None,
                daily_at="09:00",
                enabled=True,
                at=T0,
                agent_exists=True,
                active_from="07:00",
                active_to="20:00",
            )
        assert s.every_minutes == 15


class TestDefine:
    def test_create_starts_at_its_first_time_not_now(self):
        s = Schedule.create(agent_id=3, every_minutes=30, daily_at=None, enabled=True, at=T0, agent_exists=True)
        assert (s.agent_id, s.every_minutes, s.daily_at, s.enabled) == (3, 30, None, True)
        assert (s.created_at, s.updated_at, s.next_run_at) == (T0, T0, T0 + timedelta(minutes=30))
        assert s.events == []

    def test_define_restarts_the_timing_and_pauses(self):
        s = stored(next_run_at=T0)
        later = T0 + timedelta(minutes=7)
        s.define(agent_id=3, every_minutes=None, daily_at="02:00", enabled=False, at=later, agent_exists=True)
        assert (s.every_minutes, s.daily_at, s.enabled, s.next_run_at) == (None, "02:00", False, None)
        assert (s.created_at, s.updated_at) == (T0, later)

    def test_missing_agent_is_checked_before_the_timing(self):
        with pytest.raises(NotFoundError):
            Schedule.create(agent_id=3, every_minutes=None, daily_at=None, enabled=True, at=T0, agent_exists=False)
        with pytest.raises(DomainValidationError):
            Schedule.create(agent_id=3, every_minutes=1, daily_at=None, enabled=True, at=T0, agent_exists=True)


class TestFire:
    def test_asks_for_a_run_in_the_first_folder_across_the_workspace(self):
        s = stored()
        docs = ("Docs", "https://n/r", "Notion")
        assert fire(s, docs=docs)
        scope = "You may work across the git repositories in all workspace folders: /a, /b."
        [event] = s.events
        assert event == ScheduleFired(
            schedule_id=9,
            title="Triage (scheduled)",
            prompt=f"Triage the issues\n\n{scope}",
            project_dir="/a",
            cli="pi",
            model="m",
            effort="high",
            allowed_tools=("Bash(git:*)",),
            agent_id=3,
            prompt_id=7,
            prompt_version=2,
            workspace_folders=("/a", "/b"),
            docs_page=docs,
        )
        assert "Triage the issues" not in repr(event)

    def test_skips_while_a_run_is_active(self, caplog):
        s = stored()
        with caplog.at_level(logging.INFO):
            assert not fire(s, busy=True)
        assert "still running" in caplog.text
        assert s.events == []

    def test_skips_without_a_workspace_folder(self, caplog):
        s = stored()
        assert not fire(s, folders=())
        assert "no workspace folder" in caplog.text
        assert s.events == []

    def test_skips_when_the_agent_is_gone(self, caplog):
        s = stored()
        assert not fire(s, agent=None)
        assert "agent is gone" in caplog.text
        assert s.events == []

    def test_runs_now_as_a_manual_run_or_says_why_not(self):
        s = stored(enabled=False)
        s.run_now(busy=False, agent=AGENT, workspace_folders=("/a",), docs_page=None)
        [event] = s.events
        assert (event.title, event.project_dir) == ("Triage (manual)", "/a")
        with pytest.raises(InvalidOperationError, match="still running"):
            s.run_now(busy=True, agent=AGENT, workspace_folders=("/a",), docs_page=None)
        with pytest.raises(DomainValidationError, match="no workspace folder"):
            s.run_now(busy=False, agent=AGENT, workspace_folders=(), docs_page=None)
        with pytest.raises(DomainValidationError, match="agent is gone"):
            s.run_now(busy=False, agent=None, workspace_folders=("/a",), docs_page=None)
        assert len(s.events) == 1

    def test_advance_keeps_the_rhythm_from_the_time_that_fired(self):
        s = stored(next_run_at=T0.replace(tzinfo=None))  # as read back from SQLite
        s.advance(T0 + timedelta(minutes=90))
        assert s.next_run_at == T0 + timedelta(hours=2)


class TestChangeCommand:
    """Skipped only when every sign says nothing changed; any doubt runs."""

    LATER = T0 + timedelta(hours=1)

    def watched(self, **kw) -> Schedule:
        # fired_at as read back from SQLite: naive
        return stored(
            **({"change_command": "glab api mrs", "change_key": "k", "fired_at": T0.replace(tzinfo=None)} | kw)
        )

    def test_unchanged_after_a_good_run_skips_and_says_so(self, caplog):
        s = self.watched()
        with caplog.at_level(logging.INFO):
            assert not fire(s, at=self.LATER, change_key="k", last_run_ok=True)
        assert "schedule 9: nothing changed since its last run, this time is skipped" in caplog.text
        assert (s.events, s.skipped_at, s.change_key) == ([], self.LATER, "k")
        assert s.fired_at == T0.replace(tzinfo=None)

    @pytest.mark.parametrize(
        ("why", "schedule", "key", "last_run_ok", "at"),
        [
            ("changed", {}, "k2", True, LATER),
            ("unknown: the check failed", {}, None, True, LATER),
            ("its last run failed, or there is none", {}, "k", False, LATER),
            ("2 hours since it fired", {}, "k", True, T0 + timedelta(hours=2)),
            ("never fired", {"fired_at": None}, "k", True, LATER),
            ("no command", {"change_command": None, "change_key": None}, None, True, LATER),
        ],
    )
    def test_any_doubt_runs_and_keeps_the_new_fingerprint(self, why, schedule, key, last_run_ok, at):
        s = self.watched(**schedule)
        assert fire(s, at=at, change_key=key, last_run_ok=last_run_ok), why
        assert len(s.events) == 1
        assert (s.change_key, s.fired_at, s.skipped_at) == (key, at, None)

    def test_a_busy_skip_leaves_the_fingerprint(self):
        s = self.watched()
        assert not fire(s, at=self.LATER, busy=True, change_key=None, last_run_ok=True)
        assert (s.change_key, s.fired_at, s.skipped_at) == ("k", T0.replace(tzinfo=None), None)

    def test_a_longest_run_time_is_checked_and_goes_with_each_run(self):
        s = self.watched()
        kw = {"agent_id": 3, "every_minutes": 15, "daily_at": None, "enabled": True, "at": T0, "agent_exists": True}
        for bad in (4, 24 * 60 + 1):
            with pytest.raises(DomainValidationError, match="5 to 1440 minutes"):
                s.define(**kw, max_run_minutes=bad)
        s.define(**kw, max_run_minutes=90)
        assert s.max_run_minutes == 90
        s.run_now(busy=False, agent=AGENT, workspace_folders=("/a",), docs_page=None)
        assert s.events[-1].max_run_minutes == 90
        assert Schedule.create(**kw).max_run_minutes is None

    def test_run_now_ignores_the_check(self):
        s = self.watched()
        s.run_now(busy=False, agent=AGENT, workspace_folders=("/a",), docs_page=None)
        assert len(s.events) == 1
        assert (s.change_key, s.skipped_at) == ("k", None)

    def test_define_trims_it_and_a_new_command_forgets_the_fingerprint(self):
        s = self.watched()
        kw = {"agent_id": 3, "every_minutes": 15, "daily_at": None, "enabled": True, "at": T0, "agent_exists": True}
        s.define(**kw, change_command="  glab api mrs \n")
        assert (s.change_command, s.change_key) == ("glab api mrs", "k")
        s.define(**kw, change_command="glab api mrs --all")
        assert (s.change_command, s.change_key) == ("glab api mrs --all", None)
        s.define(**kw, change_command="   ")
        assert s.change_command is None
        with pytest.raises(DomainValidationError, match="at most 1000"):
            s.define(**kw, change_command="x" * 1001)
        created = Schedule.create(**kw, change_command="git log -1")
        assert (created.change_command, created.change_key, created.fired_at) == ("git log -1", None, None)
