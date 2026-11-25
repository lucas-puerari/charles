"""Workspace aggregate: folders kept once, nested ones dropped, and the event of a change."""

from pathlib import Path

import pytest

from charles.core.exceptions import DomainValidationError
from charles.modules.workspace.domain.events import EditorSet
from charles.modules.workspace.domain.events import FoldersSet
from charles.modules.workspace.domain.model import Workspace


def test_empty_by_default_and_value_equality():
    assert Workspace() == Workspace([])
    assert Workspace(["/h/a"]) != Workspace(["/h/b"])
    assert Workspace() != []
    assert Workspace(editor="vscode") != Workspace()
    assert len({Workspace(["/h/a"]), Workspace(["/h/a"])}) == 1
    assert repr(Workspace()) == "<Workspace workspace>"


def test_set_folders_keeps_each_once_and_records_the_event():
    workspace = Workspace(["/h/old"])
    workspace.set_folders([Path("/h/a/b"), Path("/h/a"), Path("/h/c"), Path("/h/a")])
    # nested and duplicate folders kept once; a parent takes its first child's position
    assert workspace.folders == ["/h/a", "/h/c"]
    assert workspace.events == [FoldersSet(folders=("/h/a", "/h/c"))]


def test_parent_takes_first_child_position_without_moving_other_folders():
    workspace = Workspace()
    workspace.set_folders([Path("/a/b"), Path("/c"), Path("/a")])
    assert workspace.folders == ["/a", "/c"]
    assert workspace.events == [FoldersSet(folders=("/a", "/c"))]


def test_parent_replaces_multiple_children_at_the_earliest_position():
    workspace = Workspace()
    workspace.set_folders([Path("/c"), Path("/a/b"), Path("/d"), Path("/a/e"), Path("/a")])
    assert workspace.folders == ["/c", "/a", "/d"]


def test_exact_duplicates_keep_their_first_position():
    workspace = Workspace()
    workspace.set_folders([Path("/a"), Path("/c"), Path("/a")])
    assert workspace.folders == ["/a", "/c"]


def test_no_folders():
    workspace = Workspace(["/h/a"])
    workspace.set_folders([])
    assert workspace.folders == []
    assert workspace.events == [FoldersSet(folders=())]


def test_set_editor_to_a_known_one_or_none():
    workspace = Workspace()
    workspace.set_editor("zed", frozenset({"zed"}))
    workspace.set_editor(None, frozenset({"zed"}))
    assert workspace.editor is None
    assert workspace.events == [EditorSet(editor="zed"), EditorSet(editor=None)]
    with pytest.raises(DomainValidationError, match="Unknown editor: vim"):
        workspace.set_editor("vim", frozenset({"zed"}))
