from charles.integrations.git import status as git_status
from charles.interfaces.rest.git.routes import git


def test_status_ready_when_installed_and_supported(client, monkeypatch):
    found = git_status.Status(path="/usr/bin/git", version="git version 2.47.1", supported=True)
    monkeypatch.setattr(git.git, "status", lambda: found)
    assert client.get("/api/git").json() == {
        "installed": True,
        "path": "/usr/bin/git",
        "version": "git version 2.47.1",
        "min_version": "2.5",
        "supported": True,
        "ready": True,
    }


def test_status_without_git(client, monkeypatch):
    monkeypatch.setattr(git.git, "status", lambda: git_status.Status(None, None, supported=False))
    body = client.get("/api/git").json()
    assert (body["installed"], body["supported"], body["ready"]) == (False, False, False)
