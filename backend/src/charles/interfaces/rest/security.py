"""Local-only access control.

* The server binds to loopback unless ``CHARLES_ALLOW_REMOTE`` says otherwise.
* Host header must be the loopback bind (blocks DNS rebinding).
* API calls need the local token: ``Authorization: Bearer <token>`` (CLI and
  plugins) or the ``charles_token`` cookie (HttpOnly, SameSite=Strict).
* The cookie is handed out only to browser requests of the platform's own origin:
  ``Sec-Fetch-Site`` must be ``same-origin`` or ``none`` (a browser always sends it
  to a loopback origin, a page cannot forge it) and ``Origin``, if sent, must be the
  server's origin. Requests without ``Sec-Fetch-Site`` get no cookie.
* Writes authenticated by the cookie need a positive same-origin signal (``Origin``
  equal to the server's origin, or ``Sec-Fetch-Site: same-origin`` without ``Origin``):
  ``SameSite`` does not separate ports, so a page on ``127.0.0.1:<other port>`` would
  otherwise ride on the cookie with a plain form POST.

Header checks stop browsers, not local processes: anything that can open a socket to
the port can send any header (see the README, "Security").
"""

from collections.abc import Awaitable
from collections.abc import Callable
import hmac
import ipaddress
from pathlib import Path
import secrets

from fastapi import Request
from fastapi import Response
from fastapi.responses import JSONResponse

COOKIE = "charles_token"
PUBLIC_API = {"/api/health"}
LOOPBACK_NAMES = ("127.0.0.1", "localhost")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# Sec-Fetch-Site values for which the cookie may be set: a request from the page itself,
# or one the user started (address bar, bookmark, reload).
COOKIE_FETCH_SITES = {"same-origin", "none"}


class RemoteBindError(ValueError):
    """``CHARLES_HOST`` is not a loopback address and remote access was not allowed."""


def is_loopback(host: str) -> bool:
    """Whether ``host`` (an IP literal or ``localhost``) only accepts local connections."""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False  # a hostname other than localhost may resolve to anything


def check_bind(host: str, *, allow_remote: bool) -> None:
    """Refuse a non-loopback bind unless explicitly allowed."""
    if not allow_remote and not is_loopback(host):
        msg = (
            f"CHARLES_HOST={host!r} is not a loopback address: Charles would expose its API beyond this machine. "
            "Use 127.0.0.1, or set CHARLES_ALLOW_REMOTE=1 if you really mean it (e.g. inside a container "
            "whose port is published only on the host's loopback)."
        )
        raise RemoteBindError(msg)


def load_or_create_token(path: Path) -> str:
    """Read the token file, creating it with 0600 permissions on first use."""
    if path.is_file():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    token = secrets.token_urlsafe(32)
    path.touch(mode=0o600)
    path.write_text(token, encoding="utf-8")
    path.chmod(0o600)
    return token


def allowed_hosts(port: int) -> set[str]:
    """Host header values accepted for a loopback bind."""
    return {f"{h}:{port}" for h in LOOPBACK_NAMES} | set(LOOPBACK_NAMES)


def server_origins(port: int) -> set[str]:
    """The platform's own origins, as browsers write them in the ``Origin`` header."""
    return {f"http://{h}:{port}" for h in LOOPBACK_NAMES}


def _error(status: int, detail: str, code: str) -> JSONResponse:
    return JSONResponse({"detail": detail, "code": code}, status_code=status)


def _bearer(request: Request) -> str | None:
    """Token from ``Authorization: Bearer`` (CLI, agents), if any."""
    auth = request.headers.get("authorization", "")
    return auth[7:].strip() if auth.lower().startswith("bearer ") else None


def may_receive_cookie(request: Request, origins: set[str]) -> bool:
    """A browser request of the platform's own origin (or one the user typed)."""
    origin = request.headers.get("origin")
    site = request.headers.get("sec-fetch-site")
    return site in COOKIE_FETCH_SITES and (origin is None or origin in origins)


def is_same_origin_write(request: Request, origins: set[str]) -> bool:
    """A positive sign that a state-changing request comes from the platform's own pages.

    A present ``Origin`` decides (``null`` from sandboxed frames is foreign); without it,
    ``Sec-Fetch-Site`` must say ``same-origin``. Neither header: refused.
    """
    origin = request.headers.get("origin")
    if origin is not None:
        return origin in origins
    return request.headers.get("sec-fetch-site") == "same-origin"


def make_guard(
    token: str, hosts: set[str], origins: set[str]
) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    """Build the HTTP middleware enforcing host, token and origin checks."""

    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.headers.get("host", "") not in hosts:
            return _error(403, "Host not allowed", "FORBIDDEN")
        path = request.url.path
        if path.startswith("/api/") and path not in PUBLIC_API:
            bearer = _bearer(request)
            given = bearer or request.cookies.get(COOKIE) or ""
            if not hmac.compare_digest(given.encode(), token.encode()):
                return _error(401, "Missing or invalid local token", "NOT_AUTHENTICATED")
            # An empty "Bearer " falls back to the cookie, so it counts as cookie auth.
            if not bearer and request.method not in SAFE_METHODS and not is_same_origin_write(request, origins):
                return _error(403, "Cross-origin request refused", "FORBIDDEN")
        response = await call_next(request)
        if (
            not path.startswith("/api/")
            and response.status_code == 200  # ruff: ignore[magic-value-comparison]
            and may_receive_cookie(request, origins)
        ):
            response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=False)
        return response

    return guard
