"""Contract tests for configurable benchmark variants."""

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from benchmark_execution.config import ProfileCatalog, load_profiles


def _catalog_data() -> dict:
    """Build a catalog covering all supported benchmark modes."""
    settings = {"model": "openai/gpt-6.2-sol", "reasoning_effort": "medium", "timeout_seconds": 30}
    return {
        "components": {
            "instructions": {"instruction_paths": ["AGENTS.md"]},
            "workflow": {"skills": [".codex/skills/speckit-run"]},
            "experiment": {"mcp_servers": [{"name": "preview", "command": "preview-mcp"}]},
        },
        "profiles": [
            dict(settings, configuration_id="vanilla", mode="baseline"),
            dict(
                settings,
                configuration_id="full",
                mode="foundation",
                components=["instructions", "workflow"],
            ),
            dict(
                settings,
                configuration_id="minus-workflow",
                mode="ablation",
                base_profile="full",
                components=["instructions"],
            ),
            dict(
                settings,
                configuration_id="plus-experiment",
                mode="experimental",
                base_profile="full",
                components=["instructions", "workflow", "experiment"],
                max_concurrency=2,
                verifier_timeout_seconds=60,
            ),
        ],
    }


def test_loads_four_modes_and_exposes_components(tmp_path: Path) -> None:
    """Resolve exact named components and bounds from a saved catalog."""
    path = tmp_path / "profiles.yaml"
    path.write_text(yaml.safe_dump(_catalog_data()), encoding="utf-8")
    catalog = load_profiles(path)
    assert catalog.profile("vanilla").components == ()
    assert catalog.profile("full").components == ("instructions", "workflow")
    assert catalog.profile("minus-workflow").components == ("instructions",)
    experimental = catalog.profile("plus-experiment")
    assert experimental.components == ("instructions", "workflow", "experiment")
    assert experimental.max_concurrency == 2
    assert experimental.verifier_timeout_seconds == 60
    assert catalog.components["instructions"].instruction_paths == (Path("AGENTS.md"),)
    assert catalog.components["experiment"].mcp_servers[0].command == "preview-mcp"
    with pytest.raises(ValueError, match="Unknown benchmark profile"):
        catalog.profile("missing")


def test_example_foundation_profile_keeps_speckit_skill_task_specific() -> None:
    """Do not inject the Speckit workflow skill into unrelated benchmark tasks."""
    catalog = load_profiles(Path("config/benchmark_profiles.example.yaml"))

    assert "speckit" in catalog.components
    assert "speckit" not in catalog.profile("foundation").components
    assert "speckit" not in catalog.profile("foundation-minus-semble").components


@pytest.mark.parametrize(
    ("index", "change", "message"),
    [
        (0, {"components": ["instructions"]}, "baseline"),
        (1, {"components": []}, "foundation"),
        (1, {"components": ["missing"]}, "unknown component"),
        (1, {"components": ["workflow", "workflow"]}, "duplicate component"),
        (1, {"configuration_id": "vanilla"}, "duplicate configuration"),
        (2, {"base_profile": "vanilla"}, "foundation base"),
        (2, {"components": ["instructions", "workflow"]}, "strict subset"),
        (3, {"components": ["experiment"]}, "strict superset"),
        (3, {"max_concurrency": 0}, "max_concurrency"),
        (3, {"verifier_timeout_seconds": -1}, "verifier_timeout_seconds"),
    ],
)
def test_rejects_invalid_profiles(index: int, change: dict, message: str) -> None:
    """Reject variants and execution bounds that would misrepresent a comparison."""
    data = _catalog_data()
    data["profiles"][index].update(change)
    with pytest.raises(ValidationError, match=message):
        ProfileCatalog.model_validate(data)


def test_credential_inputs_are_rejected_and_hidden(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep runtime auth out of both serialized settings and load errors."""
    secret = "recognizable-test-secret"
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    data = _catalog_data()
    assert secret not in ProfileCatalog.model_validate(data).model_dump_json()
    data["components"]["experiment"]["mcp_servers"][0]["env"] = {"OPENAI_API_KEY": secret}
    path = tmp_path / "profiles.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ValueError, match="extra_forbidden") as error:
        load_profiles(path)
    assert secret not in str(error.value)


def test_malformed_yaml_error_does_not_echo_configuration(tmp_path: Path) -> None:
    """Report parser failures without returning untrusted source lines."""
    path = tmp_path / "profiles.yaml"
    path.write_text("provider_token: [recognizable-test-secret\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid YAML") as error:
        load_profiles(path)
    assert "recognizable-test-secret" not in str(error.value)
