"""Folders inside the home: validation and browsing."""

from pathlib import Path

import pytest

from charles.core.exceptions import DomainValidationError
from charles.modules.workspace.domain import folders
from tests.utils.repos import fake_home


@pytest.fixture
def home(tmp_path, monkeypatch):
    return fake_home(tmp_path, monkeypatch)


def test_normalize(home, monkeypatch):
    (home / "a").mkdir()
    assert folders.normalize(f"  {home / 'a'}  ") == home / "a"
    monkeypatch.setenv("HOME", str(home))
    assert folders.normalize("") == home  # blank means the home
    with pytest.raises(DomainValidationError, match="inside your home"):
        folders.normalize("/")
    with pytest.raises(DomainValidationError, match="Not a folder"):
        folders.normalize(str(home / "nope"))


def test_browse(home):
    (home / "p" / "repo" / ".git").mkdir(parents=True)
    (home / "p" / ".hidden").mkdir()
    assert folders.browse(str(home)) == {"path": str(home), "parent": None, "dirs": ["p"], "is_repo": False}
    sub = folders.browse(str(home / "p"))
    assert sub["dirs"] == ["repo"]
    assert sub["parent"] == str(home)
    assert folders.browse(str(home / "p" / "repo"))["is_repo"]


def test_browse_an_unreadable_folder(home, monkeypatch):
    (home / "locked").mkdir()
    real_iterdir = Path.iterdir

    def iterdir(self):
        if self.name == "locked":
            raise PermissionError
        return real_iterdir(self)

    monkeypatch.setattr(Path, "iterdir", iterdir)
    with pytest.raises(DomainValidationError, match="Cannot read"):
        folders.browse(str(home / "locked"))


def test_home_is_the_user_home():
    assert folders.home() == Path.home().resolve()
