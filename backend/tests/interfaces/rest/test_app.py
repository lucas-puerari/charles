from fastapi.testclient import TestClient

from charles.interfaces.rest import app as app_module
from charles.interfaces.rest.app import create_app
from charles.interfaces.rest.security import load_or_create_token
from tests.conftest import fake_detector


class TestSecurity:
    def test_health_is_public(self, client):
        assert client.get("/api/health", headers={"Authorization": ""}).json()["status"] == "ok"

    def test_token_required(self, client):
        r = client.get("/api/sessions", headers={"Authorization": "Bearer wrong"})
        assert r.status_code == 401
        assert r.json()["code"] == "NOT_AUTHENTICATED"

    def test_foreign_host_rejected(self, client):
        r = client.get("/api/health", headers={"Host": "evil.example"})
        assert r.status_code == 403

    def test_ui_sets_cookie_that_authenticates(self, settings, database, monkeypatch, tmp_path):
        static = tmp_path / "static"
        (static / "sessions").mkdir(parents=True)
        (static / "index.html").write_text("<html>home</html>")
        (static / "insights.html").write_text("<html>insights</html>")
        (static / "sessions" / "index.html").write_text("<html>sessions</html>")
        monkeypatch.setattr(app_module, "STATIC_DIR", static)
        app = create_app(settings, database, run_worker=False)
        browser = {"Sec-Fetch-Site": "none"}  # the user opens the console
        with TestClient(app, base_url=f"http://localhost:{settings.port}", headers=browser) as c:
            assert "home" in c.get("/").text
            assert "insights" in c.get("/insights").text
            assert "sessions" in c.get("/sessions").text
            assert "home" in c.get("/unknown/route").text
            assert "home" in c.get("/../../etc/passwd").text
            assert c.get("/api/sessions").status_code == 200  # cookie now set
            assert c.get("/api/nope").status_code == 404

    def test_ui_not_built(self, client, monkeypatch, tmp_path):
        monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path / "missing")
        r = client.get("/")
        assert r.status_code == 404

    def test_dev_session_without_built_ui(self, settings, database, monkeypatch, tmp_path):
        monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path / "missing")
        app = create_app(settings, database, run_worker=False)
        page = {"Sec-Fetch-Site": "same-origin"}  # the console's fetch, relayed by the dev proxy
        with TestClient(app, base_url=f"http://localhost:{settings.port}", headers=page) as c:
            assert c.get("/api/sessions").status_code == 401
            response = c.get("/charles-session")
            assert response.status_code == 200
            assert "charles_token" in response.cookies
            assert c.get("/api/runs/cli-status").status_code == 200

    def test_lifespan_runs_worker(self, settings, database):
        settings.live_interval_s = settings.scan_interval_s = 0.01
        app = create_app(settings, database, detector=fake_detector)
        with TestClient(app, base_url=f"http://127.0.0.1:{settings.port}") as c:
            assert c.get("/api/health").status_code == 200

    def test_default_database_and_settings(self, settings, monkeypatch):
        from charles.app import settings as settings_module

        settings_module.get_settings.cache_clear()
        monkeypatch.setenv("CHARLES_HOME", str(settings.home))
        assert settings_module.get_settings().home == settings.home
        settings_module.get_settings.cache_clear()
        app = create_app(settings, run_worker=False)
        assert app.state.database.engine.url.database == str(settings.db_path)
        app.state.database.dispose()

    def test_token_file(self, tmp_path):
        path = tmp_path / "t" / "token"
        token = load_or_create_token(path)
        assert load_or_create_token(path) == token
        assert oct(path.stat().st_mode & 0o777) == "0o600"
        path.write_text("")
        assert load_or_create_token(path) != token


def test_utc_wire_dates():
    from datetime import UTC
    from datetime import datetime as dt

    from charles.interfaces.rest.schemas import _utc

    aware = dt(2026, 1, 1, tzinfo=UTC)
    assert _utc(aware) is aware
    assert _utc(None) is None
    assert _utc(dt(2026, 1, 1)).tzinfo is UTC
