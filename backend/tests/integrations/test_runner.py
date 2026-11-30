"""Running provider CLIs: output, JSON, failures and their codes."""

import sys

import pytest

from charles.integrations import runner as cli
from charles.integrations.base import ProviderError


class TestCliRunner:
    def test_run_and_json(self):
        assert cli.run([sys.executable, "-c", "print('hi')"]).strip() == "hi"
        assert cli.run([sys.executable, "-c", "import sys; print(sys.stdin.read())"], stdin="body").strip() == "body"
        assert cli.run_json([sys.executable, "-c", "print('{\"a\": 1}')"]) == {"a": 1}
        assert "err" in cli.run_all([sys.executable, "-c", "import sys; sys.stderr.write('err'); sys.exit(1)"])

    def test_failures(self):
        with pytest.raises(ProviderError, match="not installed"):
            cli.run(["/no/such/cli"])
        with pytest.raises(ProviderError, match="timed out"):
            cli.run([sys.executable, "-c", "import time; time.sleep(2)"], timeout=1)
        with pytest.raises(ProviderError) as err:
            cli.run([sys.executable, "-c", "import sys; sys.stderr.write('HTTP 401: Bad credentials'); sys.exit(1)"])
        assert err.value.code == "PROVIDER_AUTH"
        with pytest.raises(ProviderError) as err:
            cli.run([sys.executable, "-c", "import sys; sys.exit(3)"])
        assert err.value.code == "PROVIDER_ERROR"
        assert "exit code 3" in err.value.message
        with pytest.raises(ProviderError, match=r"was interrupted \(SIGINT\)") as err:
            cli.run(
                [
                    sys.executable,
                    "-c",
                    "import os, signal; signal.signal(signal.SIGINT, signal.SIG_DFL); os.kill(os.getpid(), signal.SIGINT)",
                ]
            )
        assert err.value.code == "PROVIDER_INTERRUPTED"
        with pytest.raises(ProviderError, match="invalid JSON"):
            cli.run_json([sys.executable, "-c", "print('nope')"])
        with pytest.raises(ProviderError, match="could not run"):
            cli.run_all(["/no/such/cli"])

    def test_version_and_which(self):
        assert cli.which("definitely-not-a-cli-xyz") is None
        assert cli.version(sys.executable).startswith("Python")
        assert cli.version("/no/such/cli") is None
