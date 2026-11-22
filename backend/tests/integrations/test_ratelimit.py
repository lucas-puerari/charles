"""Rate limits: parsing, sliding windows, pacing, and counting CLI calls per provider."""

import sys

import pytest

from charles.integrations import ratelimit
from charles.integrations import runner as cli
from charles.integrations.ratelimit import Limit
from charles.integrations.ratelimit import RateLimitedError
from charles.integrations.ratelimit import RateLimiter
from charles.modules.providers.domain import catalog


@pytest.fixture(autouse=True)  # ruff: ignore[pytest-fixture-autouse]
def _restore():
    before = ratelimit.limiter()
    yield
    ratelimit.configure(before)


def test_parse():
    assert ratelimit.parse("600/h") == Limit(600, 3600)
    assert ratelimit.parse(" 100 / 15m ") == Limit(100, 900)
    assert ratelimit.parse("5/s") == Limit(5, 1)
    assert ratelimit.parse("2/d") == Limit(2, 86400)
    for off in ("off", "OFF", "none", "0", ""):
        assert ratelimit.parse(off) is None
    for bad in ("600", "600/w", "-1/h", "0/h", "1/0m", "abc"):
        with pytest.raises(ValueError, match="invalid rate limit"):
            ratelimit.parse(bad)
    assert str(Limit(600, 3600)) == "600/h"
    assert str(Limit(100, 900)) == "100/15m"
    assert str(Limit(5, 1)) == "5/s"


def test_sliding_window():
    clock = [1000.0]
    limiter = RateLimiter({"gitlab": Limit(2, 60), "notion": None}, clock=lambda: clock[0])
    limiter.acquire("gitlab")
    clock[0] += 10
    limiter.acquire("gitlab")
    with pytest.raises(RateLimitedError) as err:
        limiter.acquire("gitlab")
    assert err.value.retry_in == 50
    assert err.value.code == "RATE_LIMITED"
    assert limiter.usage("gitlab") == ("2/m", 2)
    clock[0] += 51  # the first call left the window
    limiter.acquire("gitlab")
    assert limiter.usage("gitlab") == ("2/m", 2)
    for _ in range(100):
        limiter.acquire("notion")  # unlimited
    assert limiter.usage("notion") == (None, 0)
    limiter.acquire("unknown")


def test_waiting_paces_and_keeps_a_share_for_you():
    clock, slept = [0.0], []

    def sleep(seconds):
        slept.append(seconds)
        clock[0] += seconds

    limiter = RateLimiter({"notion": Limit(10, 60)}, clock=lambda: clock[0], sleep=sleep)
    for _ in range(8):  # BACKGROUND_SHARE of 10
        limiter.acquire("notion", wait=True)
        clock[0] += 1
    assert slept == []
    limiter.acquire("notion", wait=True)  # waits for the first call to leave the window
    assert slept == [52.0]
    assert limiter.usage("notion") == ("10/m", 8)
    limiter.acquire("notion")  # your own calls still fit in the reserved share
    limiter.acquire("notion")
    with pytest.raises(RateLimitedError):
        limiter.acquire("notion")
    limiter.acquire("notion", wait=True)  # 10 in the window: waits until only 7 are left
    assert slept[-1] == pytest.approx(3.0)
    limiter.acquire("unlimited", wait=True)


def test_cli_calls_count_only_inside_a_provider(monkeypatch):
    ratelimit.configure(RateLimiter({"gitlab": Limit(1, 3600)}))
    cli.run([sys.executable, "-c", "pass"])  # outside any provider: not counted
    with ratelimit.for_provider("gitlab"):
        cli.run([sys.executable, "-c", "pass"])
        with pytest.raises(RateLimitedError):
            cli.run([sys.executable, "-c", "pass"])
        with pytest.raises(RateLimitedError):
            cli.run_all([sys.executable, "-c", "pass"])
    ratelimit.configure(RateLimiter({"notion": Limit(1, 3600)}, bucket_of=catalog.bucket_of))
    with ratelimit.for_provider("notion_tasks"):
        cli.run([sys.executable, "-c", "pass"])
    with ratelimit.for_provider("notion_docs"), pytest.raises(RateLimitedError):  # same ntn login, same bucket
        cli.run([sys.executable, "-c", "pass"])
