"""The proposal aggregate and its value rules, without a database."""

from datetime import UTC
from datetime import datetime

import pytest

from charles.core.exceptions import DomainValidationError
from charles.core.exceptions import InvalidOperationError
from charles.integrations.gitlab.adapter import parse_thread
from charles.modules.proposals.domain import model as proposals
from charles.modules.proposals.domain.model import Proposal
from charles.modules.proposals.domain.model import Subject

URL = "https://gitlab.example/g/app/-/merge_requests/7#note_1"
OPTIONS = ["Hard cutover, brief downtime", "Alias for one release"]
T0 = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)


def proposal(**over) -> Proposal:
    subject = Subject.of(URL, "t", thread=parse_thread(URL), run=None, item=None)
    row = Proposal.open(
        subject,
        title="t",
        reason="r",
        options=proposals.clean_options(OPTIONS, None),
        recommended=None,
        task_id=3,
        at=T0,
    )
    for key, value in over.items():
        setattr(row, key, value)
    return row


def test_clean_options():
    assert proposals.clean_options(["  A  ", {"label": "B", "detail": " slower, safer "}], 1) == [
        {"label": "A", "detail": None},
        {"label": "B", "detail": "slower, safer"},
    ]
    bad = [
        ([], None, "1 to 4"),
        (["A", "B", "C", "D", "E"], None, "1 to 4"),
        (["A", " "], None, "needs a label"),  # refused, not dropped: dropping shifts the recommended one
        (["Same", "same"], None, "different labels"),
        (["A", "B"], 2, "between 1 and 2"),
        (["A", "x" * 301], None, "under 300"),
        (["A", {"label": "B", "detail": "x" * 1001}], None, "under 300"),
    ]
    for options, recommended, message in bad:
        with pytest.raises(DomainValidationError, match=message):
            proposals.clean_options(options, recommended)


def test_subject_of_a_run_without_item_is_named_after_its_folder():
    subject = Subject.of(None, "Which  Format?", thread=None, run=(4, "/work/app"), item=None)
    assert (subject.kind, subject.ref, subject.project, subject.url) == ("run", "run-4", "app", None)
    assert subject.key == "run:run-4:which format?"


def test_long_agent_answers_keep_their_end():
    row = proposal()
    row.say("agent", "log line\n" * 1000 + "FINAL ANSWER", T0)
    row.say("user", "start" + "x" * 5000, T0)
    agent, user = row.messages[-2]["text"], row.messages[-1]["text"]
    assert agent.endswith("FINAL ANSWER")
    assert agent.startswith("…")
    assert user.startswith("start")
    assert user.endswith("…")
    assert len(agent) == len(user) == proposals.MESSAGE_MAX


def test_only_the_run_working_on_the_answer_may_propose_again():
    row = proposal(status="answered", task_id=8)
    revision = {"title": "t2", "reason": "r", "options": [], "recommended": None, "url": None, "at": T0}
    with pytest.raises(InvalidOperationError, match="session is working"):
        row.revise(run=(3, "/work"), **revision)
    with pytest.raises(InvalidOperationError, match="session is working"):
        row.revise(run=None, **revision)
    row.revise(run=(8, "/work/app"), **revision)
    assert (row.status, row.title, row.project_dir, row.url) == ("open", "t2", "/work/app", URL)


def test_a_resolved_proposal_stays_resolved():
    row = proposal()
    row.resolve(summary="  Fixed in abc  ", by="agent", at=T0)
    row.resolve(summary="ignored", by="user", at=T0)
    assert (row.status, row.resolved_at, row.messages[-1]["text"]) == ("resolved", T0, "Fixed in abc")
    assert row.messages[-1]["closed"] is True
    row.run_ended(9, "late", ok=True, at=T0)
    assert row.status == "resolved"
    assert row.messages[-1]["run_id"] == 9


def test_a_run_stopped_by_its_usage_limit_is_flagged_in_the_chat():
    row = proposal(status="answered", task_id=9)
    row.run_ended(
        9, "pi hit its usage limit, so the run stopped: resets 3pm", ok=False, at=T0, usage_limit="resets 3pm"
    )
    assert row.status == "open"
    assert row.messages[-1] == {
        "role": "agent",
        "text": "pi hit its usage limit, so the run stopped: resets 3pm",
        "at": T0.isoformat(),
        "run_id": 9,
        "usage_limit": True,
    }


def test_every_close_leaves_its_trace_and_the_decision_reads_it():
    row = proposal()
    assert row.decision() == "closed with no answer"
    row.answered("Option 1: Hard cutover\nnow", option=0, at=T0)
    row.say("agent", "Done", T0)
    row.resolve(summary=None, by="user", at=T0)
    assert row.messages[-1] == {"role": "user", "text": "Declined.", "at": T0.isoformat(), "closed": True}
    assert row.decision() == "answer: Option 1: Hard cutover now; closed by user: Declined."
    other = proposal()
    other.resolve(summary=" ", by="charles", at=T0)
    assert other.decision() == "closed by charles: Closed."
    long = proposal()
    long.resolve(summary="x" * 500, by="agent", at=T0)
    assert long.decision() == "closed by agent: " + "x" * 299 + "…"


def test_a_proposal_waits_on_someone_else_out_of_the_users_way():
    row = proposal(status="answered", task_id=9)
    with pytest.raises(DomainValidationError, match="who must do what"):
        row.wait("  ", at=T0)
    row.wait("  merge of g/app!156\n by a maintainer ", at=T0)
    assert row.status == "waiting"
    assert row.messages[-1] == {
        "role": "agent",
        "text": "Waiting on: merge of g/app!156 by a maintainer",
        "at": T0.isoformat(),
        "waiting": True,
    }
    row.run_ended(9, "Opened g/app!156", ok=True, at=T0)
    assert row.status == "waiting"  # the run that parked it ends: it keeps waiting
    assert row.is_active
    assert row.answer_message(text="core 0.5.0 is out", option=None) == "core 0.5.0 is out"  # you may still write
    row.revise(title="t2", reason="r2", options=row.options, recommended=None, run=None, url=None, at=T0)
    assert row.status == "open"  # a new question: your turn again
    row.resolve(summary="done", by="agent", at=T0)
    with pytest.raises(InvalidOperationError, match="resolved"):
        row.wait("x", at=T0)
