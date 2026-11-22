"""Per-service rate limits on the CLI calls Charles makes (configured with env vars at startup).

Every provider CLI invocation (``glab``, ``gh``, ``ntn``) made on behalf of a provider counts as one call
in a sliding window. Over the limit, a call made for you (a fast action, a manual sync)
is refused before it runs. A background sync is paced instead: it waits for a free slot,
and only uses ``BACKGROUND_SHARE`` of the window so your own calls still get through.
"""

from collections import deque
from collections.abc import Callable
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import re
import threading
import time

from charles.integrations.base import ProviderError

UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
_SPEC = re.compile(r"^\s*(\d+)\s*/\s*(\d*)\s*([smhd])\s*$")

# Share of each window background syncs may use; the rest is kept for calls you make.
BACKGROUND_SHARE = 0.8

_current: ContextVar[str | None] = ContextVar("charles_rate_bucket", default=None)
_paced: ContextVar[bool] = ContextVar("charles_rate_paced", default=False)


class RateLimitedError(ProviderError):
    """Too many calls to a service in the current window."""

    def __init__(self, bucket: str, retry_in: int) -> None:
        """Code ``RATE_LIMITED``; the message says when to retry."""
        super().__init__(f"{bucket} rate limit reached, retry in {retry_in}s", "RATE_LIMITED")
        self.retry_in = retry_in


@dataclass(frozen=True)
class Limit:
    """``calls`` per ``seconds``."""

    calls: int
    seconds: int

    def __str__(self) -> str:
        """``600/h`` style."""
        for unit, size in sorted(UNITS.items(), key=lambda u: -u[1]):
            if self.seconds % size == 0:
                n = self.seconds // size
                return f"{self.calls}/{'' if n == 1 else n}{unit}"
        return f"{self.calls}/{self.seconds}s"  # pragma: no cover - every window is a whole number of seconds


def parse(spec: str) -> Limit | None:
    """``"600/h"``, ``"100/15m"`` or ``"off"``; raises ``ValueError`` on anything else."""
    if spec.strip().lower() in {"off", "none", "0", ""}:
        return None
    match = _SPEC.match(spec)
    if not match:
        msg = f"invalid rate limit {spec!r}: use <calls>/<unit> with unit s, m, h or d (e.g. 600/h) or 'off'"
        raise ValueError(msg)
    calls, count, unit = int(match.group(1)), int(match.group(2) or 1), match.group(3)
    if calls < 1 or count < 1:
        msg = f"invalid rate limit {spec!r}: numbers must be positive"
        raise ValueError(msg)
    return Limit(calls, count * UNITS[unit])


class RateLimiter:
    """Sliding-window counters, one per bucket; thread-safe."""

    def __init__(
        self,
        limits: dict[str, Limit | None],
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        bucket_of: Callable[[str], str] = str,
    ) -> None:
        """``limits`` maps bucket name to its limit (``None``: unlimited).

        ``bucket_of``: the bucket of a provider kind (the catalog's, given at startup; by default the kind itself).
        """
        self.limits = limits
        self.bucket_of = bucket_of
        self._clock = clock
        self._sleep = sleep
        self._calls: dict[str, deque[float]] = {b: deque() for b in limits}
        self._lock = threading.Lock()

    def _trim(self, bucket: str, now: float) -> deque[float]:
        window = self._calls.setdefault(bucket, deque())
        limit = self.limits.get(bucket)
        while limit and window and window[0] <= now - limit.seconds:
            window.popleft()
        return window

    def acquire(self, bucket: str, *, wait: bool = False) -> None:
        """Count one call. A full window raises :class:`RateLimitedError`, or with ``wait`` sleeps until a slot frees.

        Waiting callers (background syncs) stop at ``BACKGROUND_SHARE`` of the window.
        """
        limit = self.limits.get(bucket)
        if limit is None:
            return
        cap = max(1, int(limit.calls * BACKGROUND_SHARE)) if wait else limit.calls
        while True:
            with self._lock:
                now = self._clock()
                window = self._trim(bucket, now)
                if len(window) < cap:
                    window.append(now)
                    return
                # The call that must leave the window before this one fits.
                free_in = window[len(window) - cap] + limit.seconds - now
            if not wait:
                raise RateLimitedError(bucket, max(1, int(free_in + 0.999)))
            self._sleep(max(free_in, 0.01))

    def usage(self, bucket: str) -> tuple[str | None, int]:
        """``("600/h" or None, calls in the current window)`` for display."""
        limit = self.limits.get(bucket)
        with self._lock:
            used = len(self._trim(bucket, self._clock()))
        return (str(limit) if limit else None), used


_limiter = RateLimiter({})


def configure(limiter: RateLimiter) -> None:
    """Install the process-wide limiter (done at startup from settings)."""
    global _limiter  # ruff: ignore[global-statement]
    _limiter = limiter


def limiter() -> RateLimiter:
    """The process-wide limiter."""
    return _limiter


@contextmanager
def for_provider(kind: str, *, paced: bool = False) -> Generator[None]:
    """CLI calls made inside this block count against ``kind``'s bucket; ``paced`` waits instead of failing."""
    token, paced_token = _current.set(_limiter.bucket_of(kind)), _paced.set(paced)
    try:
        yield
    finally:
        _paced.reset(paced_token)
        _current.reset(token)


def check() -> None:
    """Called before every CLI run: count it against the current provider, if any."""
    bucket = _current.get()
    if bucket is not None:
        _limiter.acquire(bucket, wait=_paced.get())
