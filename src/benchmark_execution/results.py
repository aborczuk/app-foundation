"""Join task-scoped benchmark evidence and atomically publish local result bundles."""

import os
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel

from benchmark_execution.codex_events import iter_event_objects
from benchmark_execution.models import (
    BenchmarkEvent,
    BenchmarkResult,
    ComponentUsage,
    TaskRunIdentity,
    UsageTotals,
    VerifierResult,
    VerifierStatus,
)
from benchmark_execution.runner import HarborAttempt
from benchmark_execution.tool_events import collect_tool_events
from benchmark_execution.usage import collect_usage
from benchmark_execution.workflow_events import WORKFLOW_LOG_NAME, workflow_trace_id

_TIMEOUT_EXCEPTIONS = {
    "AgentSetupTimeoutError", "AgentTimeoutError", "VerifierTimeoutError", "EnvironmentStartTimeoutError",
}
_HARBOR_INTERVALS = ("environment_setup", "agent_setup", "agent_execution", "verifier")
_UNIX_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_NANOSECONDS = 1_000_000_000
_WORKFLOW_PHASE_KEYS = {
    "speckit.phase": "phase", "edit.validation": "validator", "edit.tracking": None, "qa.attempt": None,
}
_PHASE_IDENTIFIER = re.compile(r"[a-z][a-z0-9_-]{0,39}")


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
    """Read Harbor's verifier and optional trial-level measurement fields."""

    schema_version: Literal[1]
    task_id: _LocalTaskKey
    verifier_result: _VerifierEvidence | None = None
    exception_info: _ExceptionEvidence | None = None
    agent_result: object = None
    environment_setup: object = None
    agent_setup: object = None
    agent_execution: object = None
    verifier: object = None


def _read_trial_result(attempt: HarborAttempt) -> tuple[_TrialEvidence | None, Path | None]:
    """Read the single trial result beneath its task-scoped Harbor job."""
    results = list(attempt.job_directory.glob("*/result.json"))
    if not results:
        return None, None
    if len(results) != 1:
        raise ValueError("Expected one Harbor trial result")
    result = _TrialEvidence.model_validate_json(results[0].read_bytes())
    if result.task_id.path.resolve().name != attempt.task_id:
        raise ValueError("Harbor trial result belongs to a different task")
    return result, results[0].parent / "agent"


def _harbor_timings(trial: _TrialEvidence) -> Iterator[ComponentUsage]:
    """Convert complete, timezone-aware Harbor intervals to task components."""
    for phase in _HARBOR_INTERVALS:
        evidence = getattr(trial, phase)
        if not isinstance(evidence, dict):
            continue
        start, finish = evidence.get("started_at"), evidence.get("finished_at")
        if not isinstance(start, str) or not isinstance(finish, str):
            continue
        try:
            started, finished = datetime.fromisoformat(start), datetime.fromisoformat(finish)
            if started.tzinfo is None or finished.tzinfo is None or finished < started:
                continue
            epoch_offset = started - _UNIX_EPOCH
            started_ns = ((epoch_offset.days * 86_400 + epoch_offset.seconds) * _NANOSECONDS
                          + epoch_offset.microseconds * 1_000)
            if 0 < started_ns < 2**63:
                yield ComponentUsage(
                    component="harbor", phase=phase, elapsed_seconds=(finished - started).total_seconds(),
                    started_at_unix_ns=started_ns, source="harbor.trial_result",
                )
        except (ValueError, OverflowError):
            continue


def _collect_workflow_log(
    path: Path, trace_id: str, timings: list[ComponentUsage], events: list[BenchmarkEvent],
) -> None:
    """Join measurements, explicit QA retries, and failures from this trace."""
    for record in iter_event_objects(path):
        name, attrs = record.get("name"), record.get("attributes")
        if not isinstance(name, str) or name not in _WORKFLOW_PHASE_KEYS or not isinstance(attrs, dict):
            continue
        if workflow_trace_id(record.get("traceparent")) != trace_id:
            continue
        phase_key = _WORKFLOW_PHASE_KEYS[name]
        phase = attrs.get(phase_key) if phase_key else None
        started, duration = record.get("started_at_unix_ns"), record.get("duration_ns")
        if phase_key and (not isinstance(phase, str) or not _PHASE_IDENTIFIER.fullmatch(phase)):
            continue
        if type(started) is not int or type(duration) is not int:
            continue
        if started <= 0 or duration < 0 or started + duration >= 2**63:
            continue
        source = "benchmark.workflow_log"
        timings.append(ComponentUsage(
            component=name, phase=phase, elapsed_seconds=duration / _NANOSECONDS,
            started_at_unix_ns=started, source=source,
        ))
        exit_code = attrs.get("exit_code")
        attempt = attrs.get("attempt") if name == "qa.attempt" else None
        if type(attempt) is not int or attempt < 1:
            attempt = None
        if attempt is not None and attempt > 1:
            status = "unknown" if type(exit_code) is not int else "failed" if exit_code else "completed"
            events.append(BenchmarkEvent(
                kind="retry", component=name, phase=phase, attempt=attempt, status=status,
                source=source, trace_id=trace_id,
            ))
        if type(exit_code) is int and exit_code:
            events.append(BenchmarkEvent(
                kind="failure", component=name, phase=phase, attempt=attempt,
                status="failed", source=source, trace_id=trace_id,
            ))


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
    if (identity.task_id, identity.trace_id) != (attempt.task_id, attempt.trace_id):
        raise ValueError("Task identity does not match the Harbor attempt")
    rewards: dict[str, Decimal] = {}
    failure = None
    trial, agent_directory = None, None
    try:
        trial, agent_directory = _read_trial_result(attempt)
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
    events: list[BenchmarkEvent] = []
    if failure:
        events.append(BenchmarkEvent(
            kind="failure", component="harbor", name=failure, status="failed",
            source="harbor.launcher" if failure in {"wall_timeout", "harbor_process_failed"} else "harbor.trial_result",
            trace_id=identity.trace_id,
        ))
    timings = list(_harbor_timings(trial)) if trial else []
    workflow_logs = [attempt.directory / WORKFLOW_LOG_NAME]
    usage = UsageTotals()
    if trial is not None and agent_directory is not None:
        codex_log = agent_directory / "codex.txt"
        usage = collect_usage(codex_log, trial.agent_result if isinstance(trial.agent_result, dict) else None)
        events.extend(collect_tool_events(codex_log, identity))
        workflow_logs.append(agent_directory / WORKFLOW_LOG_NAME)
    for log in workflow_logs:
        _collect_workflow_log(log, identity.trace_id, timings, events)
    return BenchmarkResult(
        **identity.model_dump(),
        verifier_result=VerifierResult(status=status, rewards=rewards),
        usage_totals=usage,
        wall_clock_seconds=attempt.duration_seconds,
        component_breakdown=tuple(timings),
        events=tuple(events),
    )


def write_result(result: BenchmarkResult, attempt: HarborAttempt) -> Path:
    """Atomically publish a complete bundle without replacing an earlier result."""
    expected = (result.run_id, result.configuration_id, result.task_id)
    if (result.task_id != attempt.task_id or result.trace_id != attempt.trace_id
            or attempt.directory.parts[-3:] != expected):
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
