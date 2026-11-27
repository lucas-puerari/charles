import json

from charles.integrations.agent_cli import context


def _catalogs(tmp_path):
    opencode = tmp_path / "models.json"
    opencode.write_text(
        json.dumps(
            {
                "reseller": {"models": {"claude-opus-5-5": {"limit": {"context": 200_000}}}},
                "anthropic": {"models": {"claude-opus-5-5": {"limit": {"context": 1_000_000}}, "no-limit": {}}},
                "opencode": {
                    "models": {"big-pickle": {"limit": {"context": 128_000}}, "bad": {"limit": {"context": True}}}
                },
                "broken": "x",
                "empty": {"models": []},
            }
        )
    )
    pi = tmp_path / "models-store.json"
    pi.write_text(
        json.dumps(
            {
                "openai-codex": {"models": [{"id": "gpt-6-sol", "contextWindow": 400_000}, {"contextWindow": 1}, "x"]},
                "odd": {"models": {}},
            }
        )
    )
    codex = tmp_path / "models_cache.json"
    codex.write_text(
        json.dumps(
            {
                "models": [
                    {"slug": "gpt-5.5", "context_window": 272_000},
                    {"slug": "no-window"},
                    {"context_window": 5},
                    1,
                ]
            }
        )
    )
    other = tmp_path / "other" / "models_cache.json"
    other.parent.mkdir()
    other.write_text(json.dumps({"models": {}}))
    opencode_gpt = tmp_path / "gpt" / "models.json"
    opencode_gpt.parent.mkdir()
    opencode_gpt.write_text(json.dumps({"openai": {"models": {"gpt-5.5": {"limit": {"context": 400_000}}}}}))
    return [codex, other, opencode, pi, opencode_gpt]


def test_windows_from_both_catalogs_with_anthropic_first(tmp_path):
    known = context.windows(_catalogs(tmp_path))
    assert known["claude-opus-5-5"] == 1_000_000  # not the reseller's smaller window
    assert known["reseller/claude-opus-5-5"] == 200_000
    assert known["opencode/big-pickle"] == 128_000
    assert known["openai-codex/gpt-6-sol"] == 400_000
    assert "no-limit" not in known
    assert "bad" not in known
    assert known["gpt-5.5"] == 272_000  # codex's catalog comes first for a bare OpenAI id
    assert "no-window" not in known


def test_the_window_of_a_model(tmp_path):
    known = context.windows(_catalogs(tmp_path))
    assert context.context_window("claude-opus-5-5", known) == 1_000_000
    assert context.context_window("opencode/big-pickle", known) == 128_000
    assert context.context_window("someone/gpt-6-sol", known) == 400_000  # by its bare id
    assert context.context_window("opus[1m]", {}) == 1_000_000
    assert context.context_window("unknown", known) is None
    assert context.context_window(None, known) is None


def test_missing_or_unreadable_catalogs_know_nothing(tmp_path):
    bad = tmp_path / "models.json"
    bad.write_text("{not json")
    listed = tmp_path / "list" / "models.json"
    listed.parent.mkdir()
    listed.write_text("[1]")
    assert context.windows([tmp_path / "missing.json", bad, listed]) == {}


def test_a_catalog_is_read_again_only_when_it_changes(tmp_path):
    catalog = _catalogs(tmp_path)[2]
    assert context.windows([catalog])["opencode/big-pickle"] == 128_000
    catalog.write_text(json.dumps({"opencode": {"models": {"big-pickle": {"limit": {"context": 64_000}}}}}))
    assert context.windows([catalog])["opencode/big-pickle"] == 64_000


def test_prices_from_the_catalogs_the_model_maker_first(tmp_path):
    opencode = tmp_path / "models.json"
    opencode.write_text(
        json.dumps(
            {
                "copilot": {"models": {"gpt-6.2-sol": {"cost": {"input": 0, "output": 0}}}},
                "openai": {
                    "models": {
                        "gpt-6.2-sol": {"cost": {"input": 2, "output": 10, "cache_read": 0.1}},
                        "no-output": {"cost": {"input": 2}},
                        "odd": {"cost": "free"},
                        "negative": {"cost": {"input": -1, "output": True}},
                    }
                },
                "list": {"models": {"x": "not a model"}},
            }
        )
    )
    pi = tmp_path / "models-store.json"
    pi.write_text(
        json.dumps({"anthropic": {"models": [{"id": "claude-x", "cost": {"input": 4, "output": 20, "cacheWrite": 5}}]}})
    )
    known = context.prices([opencode, pi])
    assert known["gpt-6.2-sol"] == context.Price(2, 10, 0.1, 0)  # OpenAI's, not the reseller's
    assert known["copilot/gpt-6.2-sol"] == context.Price(0, 0)
    assert known["claude-x"] == context.Price(4, 20, 0, 5)
    assert {"no-output", "odd", "negative", "x"}.isdisjoint(known)
    assert context.lookup("claude-x[1m]", known) == context.Price(4, 20, 0, 5)
    assert context.lookup("someone/claude-x", known) == context.Price(4, 20, 0, 5)
    assert context.lookup(None, known) is None
    assert context.Price(1_000_000, 2_000_000).cost(1, 2) == 5
