from charles.integrations.tmux import client as tmux
from charles.interfaces.rest.terminal.routes import terminal


def test_status_ready_when_installed_and_supported(client, monkeypatch):
    found = tmux.Status(path="/opt/bin/tmux", version="tmux 3.5a", supported=True, terminals=2)
    monkeypatch.setattr(terminal.tmux, "status", lambda: found)
    assert client.get("/api/terminal").json() == {
        "installed": True,
        "path": "/opt/bin/tmux",
        "version": "tmux 3.5a",
        "min_version": "3.2",
        "supported": True,
        "ready": True,
        "terminals": 2,
    }
    assert client.put("/api/terminal", json={"enabled": False}).status_code == 405  # not something to turn off


def test_status_without_tmux(client, monkeypatch):
    monkeypatch.setattr(terminal.tmux, "status", lambda: tmux.Status(None, None, supported=False, terminals=0))
    body = client.get("/api/terminal").json()
    assert (body["installed"], body["supported"], body["ready"]) == (False, False, False)
