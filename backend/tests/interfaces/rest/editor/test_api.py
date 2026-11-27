"""Editor API: pick an editor among those Charles knows, and open a local path in it."""

import pytest

from charles.integrations.editor import editors
from tests.utils.repos import fake_home


@pytest.fixture
def home(tmp_path, monkeypatch):
    return fake_home(tmp_path, monkeypatch)


@pytest.fixture
def installed(monkeypatch):
    """VS Code installed (its command), the others not; the paths opened."""
    opened = []

    def find(editor):
        argv = ("/bin/code",) if editor.key == "vscode" else None
        return editors.Found(editor, argv, argv[0] if argv else None)

    monkeypatch.setattr(editors, "find", find)
    monkeypatch.setattr(editors, "open_path", lambda found, path: opened.append((found.editor.key, path)))
    return opened


def test_none_picked_at_first(client, installed):
    body = client.get("/api/editor").json()
    assert (body["selected"], body["ready"]) == (None, False)
    assert body["editors"][0] == {
        "key": "vscode",
        "name": "VS Code",
        "cli": "code",
        "installed": True,
        "path": "/bin/code",
    }
    assert [(e["key"], e["installed"], e["path"]) for e in body["editors"][1:]] == [
        ("cursor", False, None),
        ("zed", False, None),
    ]


def test_pick_an_installed_one_a_missing_one_or_none(client, installed):
    assert client.put("/api/editor", json={"editor": "vscode"}).json()["ready"] is True
    missing = client.put("/api/editor", json={"editor": "zed"}).json()
    assert (missing["selected"], missing["ready"]) == ("zed", False)
    assert client.put("/api/editor", json={"editor": None}).json()["selected"] is None
    unknown = client.put("/api/editor", json={"editor": "vim"})
    assert (unknown.status_code, unknown.json()["detail"]) == (400, "Unknown editor: vim")


def test_open_a_folder(client, installed, home):
    client.put("/api/editor", json={"editor": "vscode"})
    (home / "repo").mkdir()
    assert client.post("/api/editor/open", json={"path": str(home / "repo" / ".." / "repo")}).status_code == 204
    assert installed == [("vscode", home / "repo")]


@pytest.mark.parametrize(
    ("path", "code", "detail"),
    [
        ("repo", 400, "Not an absolute path: repo"),
        ("/", 400, "Only folders and files inside your home open in the editor"),
        ("<home>/gone", 404, "<home>/gone no longer exists"),
    ],
)
def test_a_path_it_does_not_open(client, installed, home, path, code, detail):
    client.put("/api/editor", json={"editor": "vscode"})
    response = client.post("/api/editor/open", json={"path": path.replace("<home>", str(home))})
    assert (response.status_code, response.json()["detail"]) == (code, detail.replace("<home>", str(home)))
    assert installed == []


def test_open_without_an_editor(client, installed, home):
    response = client.post("/api/editor/open", json={"path": str(home)})
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "No editor picked: choose one in Preferences, Workspace",
    )


def test_open_when_the_editor_cannot_start(client, home, monkeypatch):
    def fail(found, path):
        raise FileNotFoundError(f"{found.editor.name} is not installed")

    monkeypatch.setattr(editors, "open_path", fail)
    client.put("/api/editor", json={"editor": "zed"})
    response = client.post("/api/editor/open", json={"path": str(home)})
    assert (response.status_code, response.json()["detail"]) == (409, "Zed cannot open it: Zed is not installed")
