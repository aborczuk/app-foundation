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


def test_joins_harbor_and_trace_matched_artifacts(tmp_path: Path) -> None:
    """Join the task's measurements while ignoring malformed and foreign records."""
    identity, attempt = _attempt(tmp_path, "finished")
    interval = {"started_at": "2026-11-30T02:00:00Z", "finished_at": "2026-11-30T02:00:01.25Z"}
    trial = _trial(
        attempt, verifier_result={"rewards": {"reward": 1}}, agent_execution=interval,
        environment_setup={"started_at": 123}, verifier={"started_at": "invalid"},
        agent_result={"n_input_tokens": 100, "n_cache_tokens": 80, "n_output_tokens": 0, "cost_usd": 0.002},
    )
    agent = trial.parent / "agent"
    agent.mkdir()
    tool_record = {
        "type": "item.completed",
        "item": {"id": "item_1", "type": "mcp_tool_call", "server": "semble", "tool": "search", "status": "completed"},
    }
    (agent / "codex.txt").write_text((json.dumps(tool_record) + "\n") * 2, encoding="utf-8")
    event = {
        "name": "edit.validation", "traceparent": f"00-{identity.trace_id}-{'b' * 16}-01",
        "started_at_unix_ns": 1_796_000_000_000_000_000, "duration_ns": 250_000_000,
        "attributes": {"validator": "pytest", "exit_code": 1},
    }
    foreign = event | {"traceparent": f"00-{'c' * 32}-{'b' * 16}-01"}
    local_log = attempt.directory / "benchmark-workflow.jsonl"
    local_log.write_text(json.dumps(foreign) + "\n" + json.dumps(event | {"duration_ns": True}) + "\n",
                         encoding="utf-8")
    (agent / local_log.name).write_text(json.dumps(event) + "\n", encoding="utf-8")

    result = collect_result(identity, attempt)
    assert result.verifier_result.status == "passed"
    assert result.wall_clock_seconds == 2.5
    assert result.usage_totals.input_tokens == 100
    assert result.usage_totals.cached_input_tokens == 80
    assert result.usage_totals.output_tokens == 0
    assert result.usage_totals.cost_usd == Decimal("0.002")
    assert [(r.component, r.phase, r.elapsed_seconds) for r in result.component_breakdown] == [
        ("harbor", "agent_execution", 1.25), ("edit.validation", "pytest", 0.25),
    ]
    assert result.component_breakdown[1].started_at_unix_ns == event["started_at_unix_ns"]
    assert [(e.kind, e.component, e.trace_id) for e in result.events] == [
        ("tool", "semble", identity.trace_id), ("failure", "edit.validation", identity.trace_id),
    ]
    assert BenchmarkResult.model_validate_json(write_result(result, attempt).read_text()) == result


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


def test_records_only_explicit_qa_retries(tmp_path: Path) -> None:
    """Attribute a retry to its recorded QA invocation even without a Harbor result."""
    identity, attempt = _attempt(tmp_path, "finished")
    log = attempt.directory / "benchmark-workflow.jsonl"
    event = {
        "name": "qa.attempt", "traceparent": f"00-{identity.trace_id}-{'b' * 16}-01",
        "started_at_unix_ns": 1_796_000_000_000_000_000, "duration_ns": 250_000_000,
    }
    log.write_text("".join(json.dumps(event | {"attributes": attributes}) + "\n" for attributes in [
        {"attempt": 1, "exit_code": 1}, {"attempt": True, "exit_code": 0}, {"attempt": 2, "exit_code": 0},
    ]), encoding="utf-8")

    result = collect_result(identity, attempt)
    assert len(result.component_breakdown) == 3
    assert [(e.kind, e.component, e.attempt, e.status) for e in result.events] == [
        ("failure", "qa.attempt", 1, "failed"), ("retry", "qa.attempt", 2, "completed"),
    ]
