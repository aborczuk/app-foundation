"""Test the translation from Harbor trial evidence to durable task bundles."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from benchmark_execution.models import BenchmarkResult, TaskRunIdentity
from benchmark_execution.results import collect_result, write_result
from benchmark_execution.runner import AttemptState, HarborAttempt


def _attempt(root: Path, state: AttemptState) -> tuple[TaskRunIdentity, HarborAttempt]:
    """Create one reserved task directory and its matching identity."""
    identity = TaskRunIdentity(run_id="run", task_id="sample", configuration_id="base", trace_id="a" * 32)
    directory = root / identity.run_id / identity.configuration_id / identity.task_id
    directory.mkdir(parents=True)
    return identity, HarborAttempt(identity.task_id, directory, state, None, 2.5, identity.trace_id)


def _trial(attempt: HarborAttempt, **fields: object) -> Path:
    """Write the portion of Harbor's trial result consumed by the collector."""
    directory = attempt.job_directory / "sample__trial"
    directory.mkdir(parents=True, exist_ok=True)
    (attempt.job_directory / "result.json").write_text('{"stats": {"n_completed_trials": 1}}', encoding="utf-8")
    result = directory / "result.json"
    result.write_text(json.dumps({
        "schema_version": 1,
        "task_id": {"path": f"/dataset/{attempt.task_id}"},
        "task_name": "published-name",
        **fields,
    }), encoding="utf-8")
    return result


@pytest.mark.parametrize(("reward", "expected"), [(1, "passed"), (0, "failed")])
def test_preserves_authoritative_rewards(tmp_path: Path, reward: int, expected: str) -> None:
    """Use the verifier result even when launcher status alone is inconclusive."""
    identity, attempt = _attempt(tmp_path, "failed")
    _trial(attempt, verifier_result={"rewards": {"reward": reward, "secondary": 0.5}})
    result = collect_result(identity, attempt)
    assert result.verifier_result.status == expected
    assert result.verifier_result.rewards == {"reward": Decimal(reward), "secondary": Decimal("0.5")}
    assert result.usage_totals.input_tokens is None
    assert result.wall_clock_seconds == 2.5


@pytest.mark.parametrize(
    ("state", "exception", "expected"),
    [("timeout", None, "timeout"), ("finished", "AgentTimeoutError", "timeout"),
     ("finished", "VerifierOutputError", "error"), ("finished", None, "unknown"), ("failed", None, "error")],
)
def test_maps_missing_verifier_results(tmp_path: Path, state: AttemptState, exception: str | None, expected: str) -> None:
    """Distinguish an unobserved grade, a timeout, and a runtime error."""
    identity, attempt = _attempt(tmp_path, state)
    if exception:
        _trial(attempt, exception_info={"exception_type": exception})
    result = collect_result(identity, attempt)
    assert result.verifier_result.status == expected
    assert not result.verifier_result.rewards
    if expected in {"timeout", "error"}:
        assert result.events[0].kind == "failure"


def test_malformed_artifact_still_produces_bundle(tmp_path: Path) -> None:
    """Keep outcome evidence when Harbor leaves a corrupt result behind."""
    identity, attempt = _attempt(tmp_path, "finished")
    _trial(attempt).write_text("{", encoding="utf-8")
    result = collect_result(identity, attempt)
    assert result.verifier_result.status == "error"
    assert result.events[0].name == "invalid_trial_result"
    assert write_result(result, attempt).is_file()


def test_write_result_publishes_once_and_checks_identity(tmp_path: Path) -> None:
    """Reject mismatched identities and preserve the previously written bundle."""
    identity, attempt = _attempt(tmp_path, "finished")
    result = collect_result(identity, attempt)
    with pytest.raises(ValueError, match="identity"):
        write_result(result.model_copy(update={"task_id": "other"}), attempt)
    path = write_result(result, attempt)
    assert path == attempt.directory / "result.json"
    assert BenchmarkResult.model_validate_json(path.read_text()) == result
    with pytest.raises(FileExistsError):
        write_result(result.model_copy(update={"wall_clock_seconds": 99}), attempt)
    assert BenchmarkResult.model_validate_json(path.read_text()) == result
    assert sorted(attempt.directory.iterdir()) == [path]
