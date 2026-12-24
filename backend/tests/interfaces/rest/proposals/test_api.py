"""The proposals API: propose, list, answer and resolve, as the console and ``charles propose`` use it."""

import pytest

from charles.integrations.agent_cli import launcher
from charles.integrations.git import worktree
from charles.integrations.gitlab import actions as gitlab_actions
from charles.modules.inbox.domain.model import AttentionItem
from charles.modules.proposals.domain.model import Proposal
from charles.modules.tasks.domain.model import Task
from charles.modules.tasks.repository import TaskRepository
from tests.conftest import add_session
from tests.conftest import allow_workspace
from tests.utils.proposals import APPROVE
from tests.utils.proposals import OPTIONS
from tests.utils.proposals import SHA
from tests.utils.proposals import URL
from tests.utils.proposals import gitlab_on
from tests.utils.proposals import item_row
from tests.utils.proposals import propose
from tests.utils.proposals import resolve
from tests.utils.proposals import run_row
from tests.utils.runs import git_repo


def body(**over):
    return {"url": URL, "title": "Rollout", "reason": "Needs your call", "options": OPTIONS} | over


@pytest.fixture
def repo(tmp_path, database):
    allow_workspace(database, tmp_path)
    return git_repo(tmp_path / "app")


def test_api_flow(client, database, repo):
    created = client.post("/api/proposals", json=body(recommended=2))
    assert created.status_code == 201
    p = created.json()
    assert (p["ref"], p["recommended"], p["status"], p["run"]) == ("g/app!7", 2, "open", None)
    assert client.post("/api/proposals", json=body(url="https://h/x/-/issues/1")).status_code == 400  # no run
    legacy = client.post("/api/proposals", json=body(url=None, thread_url=URL, title="Renamed")).json()
    assert (legacy["id"], legacy["title"]) == (p["id"], "Renamed")  # the former field name still works
    structured = body(options=[{"label": "A", "detail": "fast"}, "B"])
    assert client.post("/api/proposals", json=structured).json()["options"] == [
        {"label": "A", "detail": "fast", "action": None},
        {"label": "B", "detail": None, "action": None},
    ]
    assert client.post("/api/proposals", json=body(options=["A", "a"])).status_code == 400
    client.post("/api/proposals", json=body(recommended=2))
    assert client.post("/api/proposals", json=body(options=[])).status_code == 422
    assert [r["id"] for r in client.get("/api/proposals").json()] == [p["id"]]
    (repo / ".git" / "config").write_text('[remote "origin"]\n\turl = https://gitlab.example/g/app.git\n')
    answered = client.post(f"/api/proposals/{p['id']}/answer", json={"option": 2, "text": "ok"}).json()
    assert answered["status"] == "answered"
    assert answered["run"]["status"] == "queued"
    assert client.post(f"/api/proposals/{p['id']}/answer", json={"text": "again"}).status_code == 409
    resolved = client.post(f"/api/proposals/{p['id']}/resolve", json={"by": "user"}).json()
    assert resolved["status"] == "resolved"
    assert resolved["resolved_at"] is not None
    assert client.get("/api/proposals").json() == []
    closed = client.get("/api/proposals", params={"closed": True, "ref": "g/app!7"}).json()
    assert [(r["id"], r["messages"][-1]["text"]) for r in closed] == [(p["id"], "Declined.")]
    assert client.get("/api/proposals", params={"closed": True, "project": "other/x"}).json() == []
    assert client.post(f"/api/proposals/{p['id']}/wait", json={"on": "x"}).status_code == 409  # resolved
    assert client.post("/api/proposals/999/wait", json={"on": "x"}).status_code == 404
    refused = client.post("/api/proposals", json=body())
    assert refused.status_code == 409
    assert "Already decided on this thread" in refused.text
    asked = client.post("/api/proposals", json=body(again="new reviewer comment"))
    assert asked.status_code == 201
    assert "because: new reviewer comment" in asked.json()["reason"]
    assert client.post("/api/proposals/999/resolve", json={}).status_code == 404


def test_proposals_say_which_item_they_belong_to_even_once_it_left_the_inbox(client, database, repo):
    item_id = item_row(
        database,
        source="notion_tasks",
        kind="notion_task",
        fingerprint="n",
        title="Write the rollout plan",
        url="https://www.notion.so/page-1",
        project="Ops",
        payload={"ref": "notion:page-1"},
    )
    tid = run_row(database, repo, source_item_id=item_id)
    lone = run_row(database, repo)
    propose(database, url=None, title="On a task", run_id=tid)
    propose(database, url=None, title="Alone", run_id=lone)
    with database.session() as db:
        db.get(AttentionItem, item_id).state = "done"  # closed at the source: it still tells the tab
    got = {p["title"]: (p["source"], p["item_kind"]) for p in client.get("/api/proposals").json()}
    assert got == {"On a task": ("notion_tasks", "notion_task"), "Alone": (None, None)}


def test_resolving_frees_the_worktree_kept_for_a_resume(client, database, repo, monkeypatch):
    monkeypatch.delitem(launcher.RESUME_TEMPLATES, "opencode")  # stands for a CLI that cannot resume
    workdir = repo / ".charles" / "worktrees" / "run-1"
    worktree._git("worktree", "add", str(workdir), "-b", worktree.run_branch(1), cwd=str(repo))
    sid = add_session(database, cli="claude", external_id="sess-1")
    tid = run_row(database, repo, cli="claude", session_id=sid, worktree_path=str(workdir))
    pid = propose(database, run_id=tid)
    with database.session() as db:
        assert TaskRepository(db).workdir_in_use(str(workdir))
        db.get(Task, tid).cli = "opencode"
        assert not TaskRepository(db).workdir_in_use(str(workdir))  # a session it cannot resume needs no folder
        db.get(Task, tid).cli = "claude"
        db.get(Task, tid).status = "running"
    resolve(database, pid, by="user")
    assert workdir.exists()  # its run still works there
    with database.session() as db:
        db.get(Task, tid).status = "done"
        db.get(Proposal, pid).status = "open"
    assert client.post(f"/api/proposals/{pid}/resolve", json={"by": "user"}).status_code == 200
    assert not workdir.exists()
    branches = worktree._git("branch", "--list", worktree.run_branch(1), cwd=str(repo)).stdout
    assert branches.strip() == ""  # its branch held nothing new: gone with it


def test_an_option_that_approves(client, database, monkeypatch):
    approvals = []
    monkeypatch.setattr(gitlab_actions, "approve", lambda host, ref, *, sha: approvals.append((host, ref, sha)))
    options = [{"label": "Approve", "action": APPROVE}, "Not now"]
    p = client.post("/api/proposals", json=body(options=options)).json()
    assert p["options"][0]["action"] == APPROVE
    wrong = body(options=[{"label": "Approve", "action": APPROVE | {"kind": "merge"}}, "No"])
    assert client.post("/api/proposals", json=wrong).status_code == 422
    assert client.post(f"/api/proposals/{p['id']}/answer", json={"option": 1}).status_code == 409  # GitLab off
    gitlab_on(database)
    done = client.post(f"/api/proposals/{p['id']}/answer", json={"option": 1}).json()
    assert (done["status"], done["run"]) == ("resolved", None)
    assert approvals == [("gitlab.example", "g/app!7", SHA)]


def test_a_waiting_proposal_can_still_be_answered(client, database, repo):
    p = client.post("/api/proposals", json=body()).json()
    assert client.post(f"/api/proposals/{p['id']}/wait", json={"on": ""}).status_code == 422
    waiting = client.post(f"/api/proposals/{p['id']}/wait", json={"on": "merge of g/lib!3"}).json()
    assert waiting["status"] == "waiting"
    assert waiting["messages"][-1]["waiting"] is True
    assert [r["id"] for r in client.get("/api/proposals").json()] == [p["id"]]  # still active
    (repo / ".git" / "config").write_text('[remote "origin"]\n\turl = https://gitlab.example/g/app.git\n')
    answered = client.post(f"/api/proposals/{p['id']}/answer", json={"text": "lib 0.5.0 is out"}).json()
    assert answered["status"] == "answered"
