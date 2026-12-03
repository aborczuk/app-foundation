"""Schedule isolated Harbor jobs and retain task-scoped process evidence."""

import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import TypeAdapter

from benchmark_execution.config import ProfileCatalog
from benchmark_execution.harbor_adapter import HARBOR_VERSION, PREFLIGHT_AGENT, build_harbor_config
from benchmark_execution.langfuse_export import LANGFUSE_ENV_KEYS
from benchmark_execution.models import PathIdentifier, PositiveSeconds
from benchmark_execution.workflow_events import WORKFLOW_LOG_ENV, WORKFLOW_LOG_NAME

_JOB_NAME = "trial"
_SHUTDOWN_GRACE_SECONDS = 10
_EXPORT_TIMEOUT_SECONDS = 8.0
_EXPORT_STATUS = re.compile(
    rb"accepted|configuration_(?:missing|invalid|conflict|not_private)|bundle_invalid|trace_identity_missing|"
    rb"trace_response_invalid|"
    rb"(?:trace|scores)_(?:http_[1-5][0-9]{2}|request_failed|partial_rejection)|"
    rb"codex_plugin_(?:bundle_missing|bundle_mismatch|execution_failed|export_failed)"
)
AttemptState = Literal["finished", "failed", "timeout"]


@dataclass(frozen=True)
class HarborAttempt:
    """Identify an isolated job and its launcher-level outcome."""

    task_id: str
    directory: Path
    state: AttemptState
    return_code: int | None
    duration_seconds: float
    trace_id: str
    root_span_id: str | None = None
    started_at_ns: int | None = None

    @property
    def job_directory(self) -> Path:
        """Locate Harbor's own trial artifacts within the attempt directory."""
        return self.directory / "harbor" / _JOB_NAME


def export_persisted_attempt(attempt: HarborAttempt, bundle: Path, model: str) -> str:
    """Bound export wall time independently of the saved task and filter worker diagnostics."""
    if attempt.root_span_id is None or attempt.started_at_ns is None:
        return "trace_identity_missing"
    try:
        worker = subprocess.run([
            sys.executable, "-m", "benchmark_execution.langfuse_export", str(bundle), attempt.root_span_id,
            str(attempt.started_at_ns), model,
        ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=_EXPORT_TIMEOUT_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        return "timeout"
    except OSError:
        return "worker_unavailable"
    status = worker.stdout.strip()
    if worker.returncode == 0 and _EXPORT_STATUS.fullmatch(status):
        return status.decode("ascii")
    return "worker_failed"


def _harbor_environment() -> dict[str, str]:
    """Keep exporter credentials in the benchmark controller and exporter process."""
    return {
        name: value for name, value in os.environ.items()
        if name not in LANGFUSE_ENV_KEYS and not name.startswith("LANGFUSE_CODEX_") and name != "TRACE_TO_LANGFUSE"
    }


async def _interrupt(process: asyncio.subprocess.Process) -> None:
    """Ask Harbor to clean up its trial, with a process-group fallback."""
    if process.returncode is not None:
        return
    try:
        process.send_signal(signal.SIGINT)
        await asyncio.wait_for(process.wait(), timeout=_SHUTDOWN_GRACE_SECONDS)
    except ProcessLookupError:
        pass
    except TimeoutError:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await process.wait()


async def _resolve_harbor(executable: str) -> str:
    """Check the separate Harbor installation before reserving output paths."""
    path = shutil.which(executable)
    if path is None:
        raise ValueError(f"Harbor {HARBOR_VERSION} is required. Install it with uv tool install harbor=={HARBOR_VERSION}")
    path = str(Path(path).resolve())
    process = await asyncio.create_subprocess_exec(
        path, "--version", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, start_new_session=True,
        env=_harbor_environment(),
    )
    try:
        version, _ = await asyncio.wait_for(process.communicate(), timeout=10)
    except (TimeoutError, asyncio.CancelledError):
        await _interrupt(process)
        raise
    if process.returncode != 0 or version.strip() != HARBOR_VERSION.encode():
        raise ValueError(f"Harbor CLI at {path} must be version {HARBOR_VERSION}")
    return path


async def _launch_attempt(
    executable: str,
    batch_directory: Path,
    config: dict[str, Any],
    task: dict[str, str],
    wall_timeout_seconds: float,
) -> HarborAttempt:
    """Run one Harbor job under the active task root and keep its launcher evidence."""
    from opentelemetry.trace import format_span_id, format_trace_id, get_current_span

    from benchmark_execution.telemetry import trace_environment

    task_id = Path(task["path"]).name
    directory = batch_directory / task_id
    directory.mkdir()
    span_context = get_current_span().get_span_context()
    trace_id = format_trace_id(span_context.trace_id)
    root_span_id = format_span_id(span_context.span_id)
    trace_env = trace_environment()
    agent_env = trace_env | {WORKFLOW_LOG_ENV: f"/logs/agent/{WORKFLOW_LOG_NAME}"}
    task_config = config | {
        "tasks": [task],
        "jobs_dir": str(directory / "harbor"),
        "n_concurrent_trials": 1,
        "quiet": True,
        "agents": [agent | {"env": agent.get("env", {}) | agent_env} for agent in config["agents"]],
    }
    config_path = directory / "harbor-config.json"
    config_path.write_text(json.dumps(task_config, indent=2) + "\n", encoding="utf-8")
    environment = _harbor_environment()
    environment.pop("TRACEPARENT", None)
    environment.pop("TRACESTATE", None)
    environment.update(trace_env)
    environment[WORKFLOW_LOG_ENV] = str(directory / WORKFLOW_LOG_NAME)
    environment["HARBOR_TELEMETRY"] = "off"
    if any(agent.get("import_path") == PREFLIGHT_AGENT for agent in task_config["agents"]):
        environment["PYTHONPATH"] = os.pathsep.join(filter(None, (
            str(Path(__file__).resolve().parents[1]), environment.get("PYTHONPATH"),
        )))
    started_at_ns = time.time_ns()
    started = time.monotonic()

    def attempt(state: AttemptState, return_code: int | None) -> HarborAttempt:
        """Associate every launcher outcome with its measured window and active trace."""
        return HarborAttempt(task_id, directory, state, return_code, time.monotonic() - started, trace_id,
                             root_span_id, started_at_ns)

    with (directory / "harbor.log").open("wb") as log:
        try:
            process = await asyncio.create_subprocess_exec(
                executable, "run", "--config", str(config_path),
                cwd=directory, env=environment,
                stdout=log, stderr=asyncio.subprocess.STDOUT, start_new_session=True,
            )
        except OSError as error:
            log.write(f"Unable to start Harbor: {error}\n".encode())
            return attempt("failed", None)
        try:
            return_code = await asyncio.wait_for(process.wait(), timeout=wall_timeout_seconds)
        except TimeoutError:
            await _interrupt(process)
            return attempt("timeout", process.returncode)
        except asyncio.CancelledError:
            await _interrupt(process)
            raise
    state: AttemptState = "finished" if return_code == 0 else "failed"
    return attempt(state, return_code)


async def run_batch(
    catalog: ProfileCatalog,
    profile_id: str,
    task_paths: Sequence[Path],
    *,
    profile_directory: Path,
    output_root: Path,
    run_id: str,
    wall_timeout_seconds: float,
    harbor_executable: str = "harbor",
) -> list[HarborAttempt]:
    """Run tasks at the profile's concurrency limit and return their evidence in input order."""
    from opentelemetry.context import Context

    from benchmark_execution.telemetry import benchmark_tracer

    run_id = TypeAdapter(PathIdentifier).validate_python(run_id)
    wall_timeout_seconds = TypeAdapter(PositiveSeconds).validate_python(wall_timeout_seconds)
    profile = catalog.profile(profile_id)
    batch_directory = output_root.resolve() / run_id / profile.configuration_id
    job = build_harbor_config(
        catalog, profile_id, task_paths, profile_directory=profile_directory, jobs_dir=batch_directory, job_name=_JOB_NAME,
    )
    executable = await _resolve_harbor(harbor_executable)
    batch_directory.mkdir(parents=True, exist_ok=False)
    slots = asyncio.Semaphore(job["n_concurrent_trials"])

    async def launch(task: dict[str, str]) -> HarborAttempt:
        """Hold one batch slot until the task's Harbor process exits."""
        async with slots:
            with tracer.start_as_current_span("benchmark.task", context=Context(), attributes={
                "benchmark.run_id": run_id,
                "benchmark.task_id": Path(task["path"]).name,
                "benchmark.configuration_id": profile_id,
            }):
                return await _launch_attempt(executable, batch_directory, job, task, wall_timeout_seconds)

    with benchmark_tracer() as tracer:
        async with asyncio.TaskGroup() as group:
            jobs = [group.create_task(launch(task)) for task in job["tasks"]]
    return [job.result() for job in jobs]
