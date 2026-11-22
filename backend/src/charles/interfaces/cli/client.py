"""Thin HTTP client to the platform (stdlib only)."""

import json
from typing import Any
import urllib.error
import urllib.request

from charles.app.settings import Settings


class PlatformError(Exception):
    """The platform answered with an error or could not be reached."""

    def __init__(self, message: str, status: int | None = None) -> None:
        """Keep the HTTP status when there is one."""
        self.status = status
        super().__init__(message)


# A server bound to every interface is reached on loopback: the Host allow-list accepts only loopback names.
_WILDCARDS = {"0.0.0.0", "::", ""}  # ruff: ignore[hardcoded-bind-all-interfaces] - compared against, never bound


class Client:
    """Calls ``http://<host>:<port>/api`` with the local token."""

    def __init__(self, settings: Settings, timeout: float = 10.0) -> None:
        """Resolve base URL and token."""
        host = "127.0.0.1" if settings.host in _WILDCARDS else settings.host
        self.base = f"http://{host}:{settings.port}"
        self.token_path = settings.token_path
        self.timeout = timeout

    def _token(self) -> str:
        try:
            return self.token_path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise PlatformError(f"no local token at {self.token_path}: is `charles serve` installed?") from exc

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:  # ruff: ignore[any-type]
        """Send a JSON request; return the decoded JSON body."""
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(  # ruff: ignore[suspicious-url-open-usage] - base URL is always http://<configured host>
            self.base + path,
            data=data,
            method=method,
            headers={"Authorization": f"Bearer {self._token()}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # ruff: ignore[suspicious-url-open-usage]
                return json.loads(resp.read() or b"null")
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read()).get("detail", exc.reason)
            except ValueError:
                detail = exc.reason
            raise PlatformError(str(detail), exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise PlatformError(f"platform unreachable at {self.base}: {exc}") from exc
