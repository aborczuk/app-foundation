"""Collect Harbor verifier evidence and publish local task result bundles."""

import os
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel

from benchmark_execution.models import (
    BenchmarkEvent,
    BenchmarkResult,
    TaskRunIdentity,
    UsageTotals,
    VerifierResult,
    VerifierStatus,
)
from benchmark_execution.runner import HarborAttempt

_TIMEOUT_EXCEPTIONS = {
    "AgentSetupTimeoutError", "AgentTimeoutError", "VerifierTimeoutError", "EnvironmentStartTimeoutError",
}


class _LocalTaskKey(BaseModel):
    """Identify the original local task from Harbor's discriminated task ID."""

    path: Path


class _VerifierEvidence(BaseModel):
    """Extract the authoritative Harbor grades."""

    rewards: dict[str, Decimal] | None = None


class _ExceptionEvidence(BaseModel):
    """Read the exception class without copying messages or stack traces."""

    exception_type: str


class _TrialEvidence(BaseModel):
    """Read only the result fields needed for local verifier attribution."""

    schema_version: Literal[1]
    task_id: _LocalTaskKey
    verifier_result: _VerifierEvidence | None = None
    exception_info: _ExceptionEvidence | None = None


def _read_trial_result(attempt: HarborAttempt) -> _TrialEvidence | None:
    """Read the single trial result beneath its task-scoped Harbor job."""
    results = list(attempt.job_directory.glob("*/result.json"))
    if not results:
        return None
    if len(results) != 1:
        raise ValueError("Expected one Harbor trial result")
    result = _TrialEvidence.model_validate_json(results[0].read_bytes())
    if result.task_id.path.resolve().name != attempt.task_id:
        raise ValueError("Harbor trial result belongs to a different task")
    return result


def _verifier_status(reward: Decimal | None, *, timed_out: bool, failure: str | None) -> VerifierStatus:
    """Interpret the published benchmark's binary reward and otherwise report runtime evidence."""
    if reward == 1:
        return "passed"
    if reward == 0:
        return "failed"
    if timed_out:
        return "timeout"
    if failure:
        return "error"
    return "unknown"


def collect_result(identity: TaskRunIdentity, attempt: HarborAttempt) -> BenchmarkResult:
    """Build a task bundle while preserving authoritative rewards despite launcher errors."""
    if identity.task_id != attempt.task_id:
        raise ValueError("Task identity does not match the Harbor attempt")
    rewards: dict[str, Decimal] = {}
    failure = None
    try:
        trial = _read_trial_result(attempt)
        if trial and trial.verifier_result:
            rewards = trial.verifier_result.rewards or {}
        if trial and trial.exception_info:
            failure = trial.exception_info.exception_type
    except (OSError, ValueError):
        failure = "invalid_trial_result"
    if attempt.state == "timeout":
        failure = "wall_timeout"
    elif failure is None and attempt.state == "failed":
        failure = "harbor_process_failed"
    timed_out = failure == "wall_timeout" or failure in _TIMEOUT_EXCEPTIONS
    status = _verifier_status(rewards.get("reward"), timed_out=timed_out, failure=failure)
    events = (BenchmarkEvent(kind="failure", component="harbor", name=failure),) if failure else ()
    return BenchmarkResult(
        **identity.model_dump(),
        verifier_result=VerifierResult(status=status, rewards=rewards),
        usage_totals=UsageTotals(),
        wall_clock_seconds=attempt.duration_seconds,
        component_breakdown=(),
        events=events,
    )


def write_result(result: BenchmarkResult, attempt: HarborAttempt) -> Path:
    """Atomically publish a complete bundle without replacing an earlier result."""
    expected = (result.run_id, result.configuration_id, result.task_id)
    if result.task_id != attempt.task_id or attempt.directory.parts[-3:] != expected:
        raise ValueError("Result identity does not match the attempt directory")
    path = attempt.directory / "result.json"
    temporary = NamedTemporaryFile(mode="w", dir=path.parent, prefix=".result-", encoding="utf-8", delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(result.model_dump_json(indent=2) + "\n")
            temporary.flush()
            os.fsync(temporary.fileno())
        os.link(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return path
