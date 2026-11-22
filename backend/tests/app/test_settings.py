"""Settings read from the environment."""

from pydantic import ValidationError
import pytest

from charles.app.settings import Settings
from charles.integrations.ratelimit import Limit


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("CHARLES_RATE_LIMIT_GITLAB", "60/h")
    monkeypatch.setenv("CHARLES_RATE_LIMIT_NOTION", "off")
    monkeypatch.setenv("CHARLES_RATE_LIMITS", '{"github": "10/m"}')
    limits = Settings().rate_limits()
    assert limits == {"gitlab": Limit(60, 3600), "github": Limit(10, 60), "notion": None}
    assert Settings.rate_limit_env("gitlab") == "CHARLES_RATE_LIMIT_GITLAB"
    assert Settings.rate_limit_env("github") == "CHARLES_RATE_LIMITS"
    monkeypatch.setenv("CHARLES_RATE_LIMIT_GITLAB", "lots")
    with pytest.raises(ValueError, match="invalid rate limit"):
        Settings().rate_limits()


def test_rate_limits_default_to_the_catalog(monkeypatch):
    for var in ("CHARLES_RATE_LIMIT_GITLAB", "CHARLES_RATE_LIMIT_NOTION", "CHARLES_RATE_LIMITS"):
        monkeypatch.delenv(var, raising=False)
    assert Settings().rate_limits() == {
        "gitlab": Limit(1200, 3600),
        "github": Limit(4000, 3600),
        "notion": Limit(150, 60),
    }


def test_max_concurrent_runs_bounds(tmp_path):
    assert Settings(home=tmp_path).max_concurrent_runs == 5
    assert Settings(home=tmp_path, max_concurrent_runs=1).max_concurrent_runs == 1
    with pytest.raises(ValidationError):
        Settings(home=tmp_path, max_concurrent_runs=0)
