"""Workspace API."""

import pytest

from tests.utils.repos import fake_home
from tests.utils.repos import make_repo


@pytest.fixture
def home(tmp_path, monkeypatch):
    return fake_home(tmp_path, monkeypatch)


def test_api(client, home, monkeypatch):
    make_repo(home / "work" / "app")
    assert client.get("/api/workspace").json() == {"folders": [], "repos": []}
    run = {"title": "t", "prompt": "p", "project_dir": str(home / "work" / "app"), "cli": "claude"}
    r = client.post("/api/runs", json=run)
    assert r.status_code == 400
    assert "workspace" in r.json()["detail"]
    out = client.put("/api/workspace", json={"folders": [str(home / "work")]}).json()
    assert out["folders"] == [str(home / "work")]
    assert out["repos"][0] == {
        "path": str(home / "work" / "app"),
        "name": "app",
        "remote": "grp/sub/app",
        "worktree": False,
        "branch": None,
    }
    assert client.get("/api/workspace").json() == out
    assert client.post("/api/runs", json=run).status_code == 201
    outside = client.post("/api/runs", json={**run, "project_dir": str(home)})
    assert outside.status_code == 400
    assert "outside the workspace" in outside.json()["detail"]
    assert client.get("/api/workspace/browse", params={"path": str(home)}).json()["dirs"] == ["work"]
    assert client.put("/api/workspace", json={"folders": ["/etc"]}).status_code == 400
