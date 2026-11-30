"""Check the benchmark bundle's persisted contract and validation."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from benchmark_execution.models import BenchmarkConfiguration, BenchmarkResult, TaskRunIdentity, UsageTotals


def _result_data() -> dict[str, object]:
    """Build a timed-out task with incomplete usage and a recorded retry."""
    return {
        "run_id": "batch-01",
        "task_id": "instance_project__repo-123",
        "configuration_id": "baseline",
        "trace_id": "a" * 32,
        "verifier_result": {"status": "timeout"},
        "usage_totals": {"input_tokens": 0, "cost_usd": "0.000001"},
        "wall_clock_seconds": 20.5,
        "component_breakdown": [{"component": "codex", "elapsed_seconds": 19.5}],
        "events": [{"kind": "retry", "component": "codex", "phase": "execution", "attempt": 2}],
    }


def test_result_round_trips_version_and_seven_outputs() -> None:
    """Persist stable join keys and distinguish measured zero from gaps."""
    bundle = BenchmarkResult.model_validate(_result_data())
    payload = bundle.model_dump(mode="json")

    assert payload["schema_version"] == 1
    assert set(payload) - {"schema_version", "run_id", "task_id"} == {
        "verifier_result",
        "configuration_id",
        "trace_id",
        "usage_totals",
        "wall_clock_seconds",
        "component_breakdown",
        "events",
    }
    assert payload["usage_totals"]["input_tokens"] == 0
    assert payload["usage_totals"]["output_tokens"] is None
    assert bundle.usage_totals.cost_usd == Decimal("0.000001")
    assert BenchmarkResult.model_validate_json(bundle.model_dump_json()) == bundle


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("run_id", "../outside"),
        ("task_id", "two/paths"),
        ("trace_id", "0" * 32),
        ("trace_id", "B" * 32),
        ("schema_version", 2),
        ("wall_clock_seconds", -0.1),
        ("wall_clock_seconds", float("inf")),
        ("verifier_result", {"status": "probably"}),
    ],
)
def test_result_rejects_invalid_persisted_data(field: str, value: object) -> None:
    """Reject unsafe join IDs and invalid state at the persistence boundary."""
    payload = _result_data()
    payload[field] = value
    with pytest.raises(ValidationError):
        BenchmarkResult.model_validate(payload)


def test_run_configuration_and_usage_validate_input() -> None:
    """Preserve empty usage and limit execution to valid profile settings."""
    config = {"configuration_id": "baseline", "model": "openai/example", "reasoning_effort": "medium", "timeout_seconds": 30}
    assert BenchmarkConfiguration.model_validate(config).timeout_seconds == 30
    with pytest.raises(ValidationError):
        BenchmarkConfiguration.model_validate({**config, "timeout_seconds": 0})
    with pytest.raises(ValidationError):
        BenchmarkConfiguration.model_validate({**config, "reasoning_effort": "invented"})
    assert UsageTotals().model_dump(exclude_none=True) == {}
    with pytest.raises(ValidationError):
        UsageTotals.model_validate({"input_tokens": -1})
    with pytest.raises(ValidationError):
        UsageTotals.model_validate({"input_tokens": False})


def test_identity_is_immutable() -> None:
    """Prevent changes to keys after a task has been assigned an identity."""
    keys = ("run_id", "task_id", "configuration_id", "trace_id")
    data = _result_data()
    identity = TaskRunIdentity.model_validate({key: data[key] for key in keys})
    with pytest.raises(ValidationError):
        identity.run_id = "replacement"
