"""``charles propose`` and ``charles proposal ...``: what they send to the API and print."""

from charles.integrations.agent_cli import launcher
from charles.interfaces.cli import main as cli
from charles.interfaces.cli.client import Client
from tests.utils.proposals import APPROVE
from tests.utils.proposals import OPTIONS
from tests.utils.proposals import SHA
from tests.utils.proposals import URL


def body(**over):
    return {"url": URL, "title": "Rollout", "reason": "Needs your call", "options": OPTIONS} | over


def test_cli(settings, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    sent = []

    def request(_self, method, path, payload=None):
        sent.append((method, path, payload))
        if path == "/api/proposals" and method == "GET":
            return [{"id": 3, "status": "open", "ref": "g/app!7", "title": "Rollout"}]
        if path.startswith("/api/proposals?closed=true"):
            messages = [{"role": "user", "text": "Option 2:\n Alias"}, {"role": "user", "text": "Declined."}]
            return [{"id": 2, "status": "resolved", "ref": "g/app!7", "title": "Old rollout", "messages": messages}]
        return {"id": 3, "status": "resolved" if "resolve" in path else "open"}

    monkeypatch.setattr(Client, "request", request)
    monkeypatch.setenv(launcher.RUN_ENV, "12")
    args = [
        "propose",
        URL,
        "--title",
        "Rollout",
        "--reason",
        "why",
        "--option",
        "Rename to Config::load",
        "--option",
        "B :: slower, but safe",
        "--recommend",
        "2",
    ]
    assert cli.main(args) == 0
    options = [{"label": "Rename to Config::load", "detail": None}, {"label": "B", "detail": "slower, but safe"}]
    assert sent[-1][2] == body(title="Rollout", reason="why", options=options, recommended=2, run_id=12, again=None)
    assert cli.main([*args, "--again", "a new reviewer comment"]) == 0
    assert sent[-1][2]["again"] == "a new reviewer comment"
    assert cli.main([a for a in args if a != URL]) == 0  # inside a run, no URL: the run's own decision
    assert sent[-1][2]["url"] is None
    monkeypatch.setenv(launcher.RUN_ENV, "")
    assert cli.main([*args, "--json"]) == 0
    assert sent[-1][2]["run_id"] is None
    calls = len(sent)
    assert cli.main([a for a in args if a != URL]) == 2  # outside a run a thread URL is needed
    assert len(sent) == calls
    assert cli.main(["proposal", "list"]) == 0
    assert cli.main(["proposal", "list", "--json"]) == 0
    assert cli.main(["proposal", "list", "--closed"]) == 0
    assert sent[-1][1] == "/api/proposals?closed=true"
    assert cli.main(["proposal", "list", "--closed", "--ref", "g/app!7", "--project", "g/app"]) == 0
    assert sent[-1][1] == "/api/proposals?closed=true&ref=g%2Fapp%217&project=g%2Fapp"
    assert cli.main(["proposal", "wait", "3", "--on", "merge of g/lib!3"]) == 0
    assert sent[-1] == ("POST", "/api/proposals/3/wait", {"on": "merge of g/lib!3"})
    assert cli.main(["proposal", "resolve", "3", "--summary", "Fixed in abc"]) == 0
    assert sent[-1] == ("POST", "/api/proposals/3/resolve", {"summary": "Fixed in abc", "by": "agent"})
    out = capsys.readouterr().out
    assert "proposal 3 (open)" in out
    assert "3 open     g/app!7 Rollout" in out
    assert "proposal 3 resolved" in out
    assert "2 g/app!7 Old rollout\n  user: Option 2: Alias\n  user: Declined.\n" in out


def test_draft(settings, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    sent = []
    monkeypatch.setattr(
        Client, "request", lambda _self, method, path, payload=None: sent.append((method, path, payload))
    )
    monkeypatch.setenv(launcher.RUN_ENV, "12")
    assert cli.main(["draft", "  Stored, with the ids.  "]) == 0
    assert sent == [("POST", "/api/inbox/drafts", {"run_id": 12, "text": "Stored, with the ids."})]
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("From stdin\n"))
    assert cli.main(["draft", "-"]) == 0
    assert sent[-1][2]["text"] == "From stdin"
    assert cli.main(["draft", "   "]) == 2  # nothing to save
    monkeypatch.setenv(launcher.RUN_ENV, "")
    assert cli.main(["draft", "x"]) == 2  # outside a run there is no item to put it on
    assert len(sent) == 2
    assert "draft saved" in capsys.readouterr().out


def test_review_clean(settings, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    sent = []
    monkeypatch.setattr(
        Client, "request", lambda _self, method, path, payload=None: sent.append((method, path, payload))
    )
    monkeypatch.setenv(launcher.RUN_ENV, "12")
    assert cli.main(["review-clean", "--sha", " abc123 "]) == 0
    assert sent == [("POST", "/api/runs/12/clean", {"sha": "abc123"})]
    assert "review marked clean" in capsys.readouterr().out
    monkeypatch.setenv(launcher.RUN_ENV, "")
    assert cli.main(["review-clean", "--sha", "abc123"]) == 2  # outside a run there is no review to mark
    assert len(sent) == 1


def test_propose_an_option_that_approves(settings, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    sent = []
    monkeypatch.setattr(Client, "request", lambda _self, method, path, payload=None: sent.append(payload) or {})
    monkeypatch.setenv(launcher.RUN_ENV, "12")
    args = ["propose", "--title", "Approve g/app!7?", "--reason", "clean", "--option", "Approve", "--option", "No"]
    assert cli.main([*args, "--approve", "1", "g/app!7", SHA, "--json"]) == 0
    assert sent[-1]["options"][0] == {"label": "Approve", "detail": None, "action": APPROVE}
    assert "action" not in sent[-1]["options"][1]
    for wrong in ("3", "x"):
        assert cli.main([*args, "--approve", wrong, "g/app!7", SHA]) == 2
    assert len(sent) == 1
    assert "from 1 to 2" in capsys.readouterr().err
