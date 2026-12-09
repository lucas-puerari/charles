"""Detecting whether a provider's CLI is installed and logged in."""

from charles.integrations import detect
from charles.integrations import runner as cli
from charles.integrations.base import ProviderError
from charles.integrations.gitlab import client as gitlab
from charles.integrations.gitlab.client import GitLab
from charles.integrations.notion import client as notion
from charles.integrations.notion.client import Notion


class TestDetect:
    def test_not_installed(self, monkeypatch):
        monkeypatch.setattr(cli, "which", lambda _c: None)
        st = detect.detect("gitlab", {})
        assert not st["installed"]
        assert st["error"] == "glab is not installed"

    def test_each_kind(self, monkeypatch):
        monkeypatch.setattr(cli, "which", lambda c: f"/bin/{c}")
        monkeypatch.setattr(cli, "version", lambda c: f"{c} 1.0")
        monkeypatch.setattr(gitlab, "logged_in_hosts", lambda: {"b.example": "me", "a.example": "you"})
        st = detect.detect("gitlab", {})
        assert (st["host"], st["account"], st["hosts"]) == ("a.example", "you", ["a.example", "b.example"])
        st = detect.detect("gitlab", {"host": "c.example"})
        assert not st["authenticated"]
        assert "c.example" in st["error"]
        monkeypatch.setattr(gitlab, "logged_in_hosts", dict)
        assert "any host" in detect.detect("gitlab", {})["error"]
        monkeypatch.setattr(notion, "whoami", lambda: {"name": "Ada", "user_id": "u1", "workspace": "Acme"})
        st = detect.detect("notion_tasks", {})
        assert (st["account"], st["user_id"], st["authenticated"]) == ("Ada · Acme", "u1", True)
        monkeypatch.setattr(notion, "whoami", lambda: {"name": "Ada", "user_id": "u1", "workspace": ""})
        assert detect.detect("notion_tasks", {})["account"] == "Ada"

    def test_notion_not_logged_in(self, monkeypatch):
        monkeypatch.setattr(cli, "which", lambda c: f"/bin/{c}")
        monkeypatch.setattr(cli, "version", lambda _c: None)

        def denied():
            raise ProviderError("ntn: not logged in", "PROVIDER_AUTH")

        monkeypatch.setattr(notion, "whoami", denied)
        st = detect.detect("notion_tasks", {})
        assert not st["authenticated"]
        assert "hosts" not in st

    def test_cli_that_hangs_is_asked_once(self, monkeypatch):
        monkeypatch.setattr(cli, "which", lambda c: f"/bin/{c}")
        monkeypatch.setattr(cli, "version", lambda _c: None)
        calls = []

        def hangs():
            calls.append(1)
            raise ProviderError("glab could not run: timed out after 30 seconds")

        monkeypatch.setattr(gitlab, "logged_in_hosts", hangs)
        st = detect.detect("gitlab", {})
        assert (st["authenticated"], st["error"], len(calls)) == (
            False,
            "glab could not run: timed out after 30 seconds",
            1,
        )

    def test_listing_hosts_after_a_refused_login_never_raises(self, monkeypatch):
        monkeypatch.setattr(cli, "which", lambda c: f"/bin/{c}")
        monkeypatch.setattr(cli, "version", lambda _c: None)
        answers = iter([{"a.example": "me"}])

        def logged_in_hosts():
            try:
                return next(answers)
            except StopIteration:
                raise ProviderError("glab could not run: timed out after 30 seconds") from None

        monkeypatch.setattr(gitlab, "logged_in_hosts", logged_in_hosts)
        st = detect.detect("gitlab", {"host": "c.example"})
        assert not st["authenticated"]
        assert "c.example" in st["error"]
        assert "hosts" not in st

    def test_factory(self):
        assert isinstance(detect.default_factory("gitlab", {}), GitLab)
        assert isinstance(detect.default_factory("notion_tasks", {}), Notion)
        assert isinstance(detect.default_factory("notion_docs", {}), notion.NotionDocs)
