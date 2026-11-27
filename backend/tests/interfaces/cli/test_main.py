import io
import threading
import time

import pytest

from charles.app.worker import Loop
from charles.app.worker import Worker
from charles.interfaces.cli import main as cli
from charles.interfaces.cli.client import Client
from charles.interfaces.cli.client import PlatformError


@pytest.fixture
def use_settings(settings, monkeypatch):
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    return settings


class TestClientCommands:
    def test_sessions_and_insights_render(self, use_settings, monkeypatch, capsys):
        sessions = {
            "items": [{"online": True, "cli": "pi", "status": "idle", "project_dir": None, "title": None}],
            "total": 1,
        }
        totals = {"sessions": 1, "requests": 2, "turns": 3, "tokens_out": 4, "cache_read": 5, "cache_write": 6}
        insights = {
            "days": 7,
            "online": 1,
            "totals": totals,
            "top_sessions": [{"share": 0.5, "cli": "pi", "turns": 3, "title": None, "project_dir": "/w"}],
        }
        responses = {"/api/sessions?limit=20&online=true": sessions, "/api/insights?days=7": insights}
        monkeypatch.setattr(Client, "request", lambda _self, _m, p, _b=None: responses[p])
        assert cli.main(["sessions", "--online"]) == 0
        assert cli.main(["insights", "--days", "7"]) == 0
        assert cli.main(["insights", "--days", "7", "--json"]) == 0
        out = capsys.readouterr().out
        assert "● pi" in out
        assert "50.0%" in out
        assert '"days":7' in out

    def test_platform_error_exit_code(self, use_settings, capsys):
        assert cli.main(["sessions"]) == 2
        assert "no local token" in capsys.readouterr().err

    def test_serve(self, use_settings, monkeypatch):
        import uvicorn

        called = {}

        def fake_run(app, **kw):
            called.update(kw)
            app.state.database.dispose()  # mock server never enters the app lifespan

        monkeypatch.setattr(uvicorn, "run", fake_run)
        monkeypatch.setattr(cli.tmux, "available", lambda: True)
        assert cli.main(["serve"]) == 0
        assert called["host"] == "127.0.0.1"

    def test_serve_refuses_to_start_without_tmux(self, use_settings, monkeypatch, capsys):
        import uvicorn

        monkeypatch.setattr(uvicorn, "run", lambda *_a, **_kw: pytest.fail("must not start"))
        assert cli.main(["serve"]) == 2
        assert "Charles needs tmux 3.2 or later: install it (brew install tmux)" in capsys.readouterr().err

    def test_serve_refuses_remote_bind(self, use_settings, monkeypatch, capsys):
        import uvicorn

        monkeypatch.setattr(uvicorn, "run", lambda *_a, **_kw: pytest.fail("must not start"))
        monkeypatch.setattr(cli.tmux, "available", lambda: True)
        use_settings.host = "0.0.0.0"  # ruff: ignore[hardcoded-bind-all-interfaces] - the unsafe bind under test
        assert cli.main(["serve"]) == 2
        assert "CHARLES_ALLOW_REMOTE=1" in capsys.readouterr().err


def test_conversation_and_prompt_commands(use_settings, monkeypatch, capsys):
    """CLI renders conversations and prompts, and restores a prompt version."""
    calls = []
    prompt = {"id": 12, "name": "Fix", "body": "old", "use_for": None, "version": 1}
    responses = {
        "/api/sessions/4/conversation?offset=0&limit=200": {"items": [{"text": "hello"}], "available": True},
        "/api/sessions/4/conversation?offset=2&limit=5": {"items": [], "available": False, "reason": "missing"},
        "/api/prompts/12": prompt,
        "/api/prompts/12/revisions": [{"version": 1, "reason": None}, {"version": 2, "reason": "Restored version 1"}],
        "/api/prompts/12/revisions/1/restore": prompt | {"version": 2},
    }

    def request(_self, method, path, body=None):
        calls.append((method, path, body))
        return responses[path]

    monkeypatch.setattr(Client, "request", request)
    assert cli.main(["conversation", "4"]) == 0
    assert cli.main(["conversation", "4", "--offset", "2", "--limit", "5"]) == 0
    assert cli.main(["conversation", "4", "--json"]) == 0
    assert cli.main(["prompt", "show", "12"]) == 0
    assert cli.main(["prompt", "show", "12", "--json"]) == 0
    assert cli.main(["prompt", "history", "12"]) == 0
    assert cli.main(["prompt", "history", "12", "--json"]) == 0
    assert cli.main(["prompt", "restore", "12", "1"]) == 0
    assert calls[-1] == ("POST", "/api/prompts/12/revisions/1/restore", None)
    out = capsys.readouterr().out
    assert "v1: -\nv2: Restored version 1" in out
    with pytest.raises(SystemExit):
        cli.main(["retro", "runs"])  # the retrospective is gone


class TestClient:
    def test_roundtrip_and_errors(self, client, settings, monkeypatch):
        import urllib.request

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake_urlopen(req, timeout):
            r = client.request(req.get_method(), req.full_url, content=req.data, headers=dict(req.header_items()))
            if r.status_code >= 400:
                import urllib.error

                raise urllib.error.HTTPError(req.full_url, r.status_code, "err", {}, io.BytesIO(r.content))
            return Resp(r.content)

        monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
        c = Client(settings)
        assert c.request("GET", "/api/health")["status"] == "ok"
        with pytest.raises(PlatformError) as err:
            c.request("GET", "/api/sessions/42")
        assert err.value.status == 404
        assert "not found" in str(err.value).lower()
        with pytest.raises(PlatformError) as err:
            c.request("POST", "/api/runs", {"cli": "x"})
        assert err.value.status == 422

    def test_non_json_error_body(self, settings, monkeypatch):
        import urllib.error
        import urllib.request

        settings.token_path.parent.mkdir(parents=True)
        settings.token_path.write_text("t")

        def fail(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 500, "boom", {}, io.BytesIO(b"<html>"))

        monkeypatch.setattr(urllib.request, "urlopen", fail)
        with pytest.raises(PlatformError, match="boom"):
            Client(settings).request("GET", "/api/x")

    def test_unreachable(self, settings):
        settings.token_path.parent.mkdir(parents=True)
        settings.token_path.write_text("t")
        settings.port = 1
        with pytest.raises(PlatformError, match="unreachable"):
            Client(settings, timeout=0.5).request("GET", "/api/health")


class TestWorker:
    def test_loop_survives_errors(self):
        stop = threading.Event()
        calls = []

        def step():
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError
            stop.set()

        loop = Loop("t", 0.01, step, stop)
        loop.start()
        loop.join(2)
        assert len(calls) == 2

    def test_worker_steps(self, settings, database):
        settings.live_interval_s = settings.scan_interval_s = settings.provider_check_s = 0.01
        from tests.conftest import fake_detector
        from tests.conftest import fake_factory

        w = Worker(settings, database, fake_factory, fake_detector)
        w.start()
        time.sleep(0.05)
        w.stop()
        assert all(not loop.is_alive() for loop in w.loops)


ANY = "0.0.0.0"  # ruff: ignore[hardcoded-bind-all-interfaces] - compared against, never bound


@pytest.mark.parametrize(
    ("host", "base"),
    [(ANY, "http://127.0.0.1:7777"), ("::", "http://127.0.0.1:7777"), ("localhost", "http://localhost:7777")],
)
def test_client_reaches_a_server_bound_to_every_interface_on_loopback(tmp_path, host, base):
    from charles.app.settings import Settings
    from charles.interfaces.cli.client import Client

    settings = Settings(home=tmp_path, host=host, port=7777)
    assert Client(settings).base == base


class TestRun:
    """``charles run``: the CLI in Charles' terminal, shown here; without tmux, refused."""

    @pytest.fixture
    def execs(self, monkeypatch):
        calls = []
        monkeypatch.setattr(cli.os, "execvpe", lambda file, argv, env: calls.append((file, argv, env)))
        monkeypatch.setenv("TMUX", "/tmp/tmux-501/default,1,0")
        monkeypatch.setenv("KEEP", "1")
        return calls

    def test_starts_in_a_terminal_then_attaches(self, use_settings, execs, monkeypatch, tmp_path):
        started = []
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(cli.tmux, "available", lambda: True)
        monkeypatch.setattr(cli.tmux, "start", lambda name, argv, **kw: started.append((name, argv, kw)) or 5)
        assert cli.main(["run", "claude", "--model", "opus", "-c"]) == 0
        (name, argv, kw) = started[0]
        assert name.startswith("charles-claude-")
        assert argv == ["claude", "--model", "opus", "-c"]
        assert kw["cwd"] == str(tmp_path)
        assert kw["env"]["KEEP"] == "1"
        assert "TMUX" not in kw["env"]
        file, attach, env = execs[0]
        assert (file, attach) == ("tmux", ["tmux", "-L", "charles", "attach-session", "-t", name])
        assert "TMUX" not in env  # attaches from inside another tmux too

    def test_without_tmux_it_is_refused(self, use_settings, execs, monkeypatch, capsys):
        monkeypatch.setattr(cli.tmux, "available", lambda: False)
        assert cli.main(["run", "pi"]) == 2
        assert execs == []
        assert "Charles needs tmux 3.2 or later" in capsys.readouterr().err

    def test_a_terminal_that_cannot_start(self, use_settings, execs, monkeypatch, capsys):
        def broken(*_a, **_k):
            raise cli.tmux.TerminalError("tmux 3.1 does not know -e")

        monkeypatch.setattr(cli.tmux, "available", lambda: True)
        monkeypatch.setattr(cli.tmux, "start", broken)
        assert cli.main(["run", "opencode"]) == 2
        assert execs == []
        assert "does not know -e" in capsys.readouterr().err

    def test_only_known_clis(self, use_settings, capsys):
        with pytest.raises(SystemExit):
            cli.main(["run", "bash"])


def test_run_refuses_a_cli_turned_off(use_settings, monkeypatch, capsys):
    monkeypatch.setattr(Client, "request", lambda *_a: ["claude", "opencode"])
    monkeypatch.setattr(cli.os, "execvpe", lambda *_a: pytest.fail("a CLI turned off must not start"))
    assert cli.main(["run", "pi"]) == 2
    assert "pi is turned off in Charles (Integrations, CLIs)" in capsys.readouterr().err
