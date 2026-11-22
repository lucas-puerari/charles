"""Token hand-out, Origin checks on cookie-authenticated writes and the loopback bind (R1, R8)."""

from collections.abc import Iterator

from fastapi.testclient import TestClient
import pytest

from charles.app.settings import Settings
from charles.database.engine import Database
from charles.interfaces.rest.app import create_app
from charles.interfaces.rest.security import COOKIE
from charles.interfaces.rest.security import RemoteBindError
from charles.interfaces.rest.security import check_bind
from charles.interfaces.rest.security import is_loopback

PROFILE = {"name": "Ada", "language": "English"}


@pytest.fixture
def browser(settings: Settings, database: Database) -> Iterator[TestClient]:
    """A client with no Bearer token, like a browser tab on the console."""
    app = create_app(settings, database, run_worker=False)
    with TestClient(app, base_url=f"http://localhost:{settings.port}") as c:
        yield c


@pytest.fixture
def token(settings: Settings, browser: TestClient) -> str:
    """The local token (``browser`` creates it)."""
    return settings.token_path.read_text().strip()


def other_port(settings: Settings) -> int:
    return settings.port + 1


class TestCookieHandout:
    @pytest.mark.parametrize(
        "headers",
        [
            {"Sec-Fetch-Site": "none"},  # address bar, bookmark
            {"Sec-Fetch-Site": "same-origin"},  # the console's own fetch or link
            {"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost:{port}"},
            {"Sec-Fetch-Site": "same-origin", "Origin": "http://127.0.0.1:{port}"},
        ],
    )
    def test_same_origin_gets_cookie(self, browser, settings, headers):
        headers = {k: v.format(port=settings.port) for k, v in headers.items()}
        r = browser.get("/charles-session", headers=headers)
        assert r.status_code == 200
        assert COOKIE in r.cookies

    @pytest.mark.parametrize(
        "headers",
        [
            {},  # curl or any non-browser client that sends no Sec-Fetch-Site
            {"Sec-Fetch-Site": "cross-site"},
            {"Sec-Fetch-Site": "same-site"},  # another port of 127.0.0.1/localhost
            {"Sec-Fetch-Site": "same-origin", "Origin": "http://127.0.0.1:{other}"},
            {"Sec-Fetch-Site": "none", "Origin": "http://evil.example"},
            {"Sec-Fetch-Site": "same-origin", "Origin": "null"},  # sandboxed frame, file://
            {"Origin": "http://localhost:{port}"},  # right Origin but no Sec-Fetch-Site
        ],
    )
    def test_foreign_or_unknown_gets_no_cookie(self, browser, settings, headers):
        headers = {k: v.format(port=settings.port, other=other_port(settings)) for k, v in headers.items()}
        r = browser.get("/charles-session", headers={"Host": "localhost", **headers})
        assert r.status_code == 200
        assert COOKIE not in r.cookies
        assert "set-cookie" not in r.headers

    def test_spoofed_host_cross_site_gets_no_cookie(self, browser, monkeypatch, tmp_path):
        from charles.interfaces.rest import app as app_module

        (tmp_path / "index.html").write_text("<html>console</html>")
        monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path)
        # curl -H 'Host: localhost' -H 'Sec-Fetch-Site: cross-site' http://127.0.0.1:<port>/
        r = browser.get("/", headers={"Host": "localhost", "Sec-Fetch-Site": "cross-site"})
        assert r.status_code == 200
        assert "console" in r.text
        assert "set-cookie" not in r.headers
        assert COOKIE in browser.get("/", headers={"Sec-Fetch-Site": "none"}).cookies  # the same page, typed

    def test_no_cookie_on_errors_or_api(self, browser, monkeypatch, tmp_path):
        from charles.interfaces.rest import app as app_module

        monkeypatch.setattr(app_module, "STATIC_DIR", tmp_path / "missing")
        same = {"Sec-Fetch-Site": "same-origin"}
        assert "set-cookie" not in browser.get("/", headers=same).headers  # 404: UI not built
        r = browser.get("/api/health", headers=same)
        assert r.status_code == 200
        assert "set-cookie" not in r.headers


class TestCookieWrites:
    @pytest.fixture
    def tab(self, browser: TestClient, token: str) -> TestClient:
        browser.cookies.set(COOKIE, token)
        return browser

    def test_same_origin_reads_and_writes(self, tab, settings):
        assert tab.get("/api/profile").status_code == 200  # reads need no Origin
        origin = {"Origin": f"http://localhost:{settings.port}"}
        assert tab.put("/api/profile", json=PROFILE, headers=origin).status_code == 200
        origin = {"Origin": f"http://127.0.0.1:{settings.port}"}
        assert tab.put("/api/profile", json=PROFILE, headers=origin).status_code == 200
        assert tab.put("/api/profile", json=PROFILE, headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200

    @pytest.mark.parametrize(
        "headers",
        [
            {"Origin": "http://127.0.0.1:{other}", "Sec-Fetch-Site": "same-site"},  # form on another local port
            {"Origin": "http://localhost:{other}"},
            {"Origin": "http://evil.example", "Sec-Fetch-Site": "cross-site"},
            {"Origin": "null"},
            {"Origin": "http://127.0.0.1:{other}", "Sec-Fetch-Site": "same-origin"},  # Origin decides
            {"Sec-Fetch-Site": "same-site"},
            {"Sec-Fetch-Site": "none"},
            {},  # no signal at all
        ],
    )
    def test_cross_origin_write_refused(self, tab, settings, headers):
        headers = {k: v.format(other=other_port(settings)) for k, v in headers.items()}
        r = tab.post("/api/inbox/1/done", headers=headers)  # a body-less form POST: no CORS preflight
        assert r.status_code == 403
        assert r.json()["code"] == "FORBIDDEN"
        r = tab.put("/api/profile", json=PROFILE, headers=headers)
        assert r.status_code == 403

    def test_empty_bearer_counts_as_cookie_auth(self, tab, settings):
        r = tab.put("/api/profile", json=PROFILE, headers={"Authorization": "Bearer ", "Origin": "http://evil.example"})
        assert r.status_code == 403

    def test_bearer_writes_need_no_origin(self, browser, token):
        bearer = {"Authorization": f"Bearer {token}"}
        assert browser.put("/api/profile", json=PROFILE, headers=bearer).status_code == 200
        assert browser.put("/api/profile", json=PROFILE, headers=bearer | {"Origin": "null"}).status_code == 200

    def test_bad_token_is_401_before_origin(self, browser):
        r = browser.post("/api/inbox/1/done", headers={"Origin": "http://evil.example"})
        assert r.status_code == 401


class TestBind:
    @pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.2", "::1", "localhost", "LOCALHOST"])
    def test_loopback(self, host):
        assert is_loopback(host)
        check_bind(host, allow_remote=False)

    @pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.10", "example.com"])  # ruff: ignore[hardcoded-bind-all-interfaces]
    def test_remote_refused_without_opt_in(self, host):
        assert not is_loopback(host)
        with pytest.raises(RemoteBindError, match="CHARLES_ALLOW_REMOTE=1"):
            check_bind(host, allow_remote=False)
        check_bind(host, allow_remote=True)

    def test_create_app_refuses_remote_host(self, settings, database):
        settings.host = "0.0.0.0"  # ruff: ignore[hardcoded-bind-all-interfaces] - the unsafe bind under test
        with pytest.raises(RemoteBindError):
            create_app(settings, database, run_worker=False)

    def test_allow_remote_from_env(self, settings, database, monkeypatch):
        monkeypatch.setenv("CHARLES_ALLOW_REMOTE", "1")
        monkeypatch.setenv("CHARLES_HOST", "0.0.0.0")  # ruff: ignore[hardcoded-bind-all-interfaces]
        opted_in = Settings(home=settings.home, port=settings.port)
        assert opted_in.allow_remote
        app = create_app(opted_in, database, run_worker=False)
        assert app.state.settings.host == "0.0.0.0"  # ruff: ignore[hardcoded-bind-all-interfaces]
