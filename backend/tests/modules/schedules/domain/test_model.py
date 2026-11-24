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


def fire(schedule: Schedule, *, busy=False, agent=AGENT, folders=("/a", "/b"), docs=None) -> bool:
    return schedule.fire(busy=busy, agent=agent, workspace_folders=folders, docs_page=docs)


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
