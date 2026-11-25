"""Editors found by their command, else by their macOS app; a path opened without a shell, not waited for."""

import subprocess
import sys

import pytest

from charles.integrations.editor import editors

VSCODE = editors.by_key("vscode")


def test_the_catalog():
    assert {"vscode", "cursor", "zed"} == editors.KEYS
    assert editors.Editor("vscode", "VS Code", "code", "Visual Studio Code") == VSCODE
    assert editors.by_key("vim") is None
    assert editors.app_dirs()[0].as_posix() == "/Applications"


def test_found_by_its_command(monkeypatch):
    monkeypatch.setattr(editors.shutil, "which", lambda cli: f"/usr/local/bin/{cli}")
    assert editors.find(VSCODE) == editors.Found(VSCODE, ("/usr/local/bin/code",), "/usr/local/bin/code")


def test_found_by_its_macos_app(monkeypatch, tmp_path):
    (tmp_path / "apps" / "Visual Studio Code.app").mkdir(parents=True)
    monkeypatch.setattr(editors.shutil, "which", lambda _cli: None)
    monkeypatch.setattr(editors, "app_dirs", lambda: (tmp_path / "none", tmp_path / "apps"))
    monkeypatch.setattr(sys, "platform", "darwin")
    app = str(tmp_path / "apps" / "Visual Studio Code.app")
    assert editors.find(VSCODE) == editors.Found(VSCODE, ("open", "-a", app), app)
    zed = editors.by_key("zed")
    assert editors.find(zed) == editors.Found(zed, None, None)  # neither its command nor its app


def test_apps_count_only_on_macos(monkeypatch, tmp_path):
    (tmp_path / "Visual Studio Code.app").mkdir()
    monkeypatch.setattr(editors.shutil, "which", lambda _cli: None)
    monkeypatch.setattr(editors, "app_dirs", lambda: (tmp_path,))
    monkeypatch.setattr(sys, "platform", "linux")
    assert editors.find(VSCODE).argv is None


def test_open_path_starts_the_editor_detached(monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(editors.subprocess, "Popen", lambda argv, **kw: started.append((argv, kw)))
    editors.open_path(editors.Found(VSCODE, ("open", "-a", "/A/VS.app"), "/A/VS.app"), tmp_path)
    assert started == [
        (
            ["open", "-a", "/A/VS.app", str(tmp_path)],
            {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "start_new_session": True,
            },
        )
    ]
    with pytest.raises(FileNotFoundError, match="VS Code is not installed"):
        editors.open_path(editors.Found(VSCODE, None, None), tmp_path)
