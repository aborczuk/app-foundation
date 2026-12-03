"""Exercise scheduling and process cleanup with a local CLI test double."""

import asyncio
import json
import os
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from time import monotonic

import pytest

from benchmark_execution import runner
from benchmark_execution.config import ProfileCatalog
from benchmark_execution.runner import run_batch

pytestmark = pytest.mark.skipif(find_spec("opentelemetry") is None, reason="requires the benchmark extra")


@pytest.fixture
def cli(tmp_path: Path) -> Path:
    """Provide a predictable subprocess that can finish or handle an interrupt."""
    executable = tmp_path / "harbor"
    executable.write_text(f"#!{sys.executable}\n" + """
import json
import os
import signal
import sys
import time
from pathlib import Path

if sys.argv[1:] == ["--version"]:
    print("0.27.0")
    raise SystemExit(0)

config = json.loads(Path(sys.argv[sys.argv.index("--config") + 1]).read_text())
task = Path(config["tasks"][0]["path"]).name
if "LANGFUSE_SECRET_KEY" in os.environ:
    Path("langfuse-secret-present").touch()
Path("trace-context.json").write_text(json.dumps({
    name: os.environ[name] for name in ("TRACEPARENT", "TRACESTATE", "BENCHMARK_WORKFLOW_LOG") if name in os.environ
}))

def stop(*_):
    Path("stopped").touch()
    raise SystemExit(130)

signal.signal(signal.SIGINT, stop)
Path("times").write_text(str(time.monotonic()))
print(task, flush=True)
time.sleep(30 if task == "slow" else 0.25)
with Path("times").open("a") as handle:
    handle.write(f"\\n{time.monotonic()}")
trial = Path(config["jobs_dir"]) / config["job_name"] / "local-test"
trial.mkdir(parents=True)
(trial / "result.json").write_text(json.dumps({
    "schema_version": 1,
    "task_id": {"path": config["tasks"][0]["path"]},
    "verifier_result": {"rewards": {"reward": int(task != "failure")}},
}))
raise SystemExit(1 if task == "failure" else 0)
""", encoding="utf-8")
    executable.chmod(0o700)
    return executable


def _arguments(root: Path, cli: Path, *names: str) -> dict:
    """Prepare valid task inputs and a bounded baseline profile."""
    paths = []
    for name in names:
        directory = root / "tasks" / name
        directory.mkdir(parents=True)
        (directory / "task.toml").touch()
        paths.append(directory)
    catalog = ProfileCatalog.model_validate({"profiles": [{
        "configuration_id": "vanilla",
        "mode": "baseline",
        "model": "openai/gpt-6.2-sol",
        "reasoning_effort": "medium",
        "timeout_seconds": 10,
        "max_concurrency": 2,
    }]})
    return {
        "catalog": catalog,
        "profile_id": "vanilla",
        "task_paths": paths,
        "profile_directory": root,
        "output_root": root / "runs",
        "run_id": "measurement",
        "harbor_executable": str(cli),
    }


def test_bounds_concurrency_and_keeps_task_outputs_separate(tmp_path: Path, cli: Path) -> None:
    """Keep at most two active jobs and preserve successful siblings on a failure."""
    arguments = _arguments(tmp_path, cli, "first", "second", "failure")
    attempts = asyncio.run(run_batch(**arguments, wall_timeout_seconds=5))
    assert [attempt.task_id for attempt in attempts] == ["first", "second", "failure"]
    assert [attempt.state for attempt in attempts] == ["finished", "finished", "failed"]
    intervals = []
    for attempt in attempts:
        assert attempt.directory == tmp_path / "runs" / "measurement" / "vanilla" / attempt.task_id
        assert (attempt.directory / "harbor.log").read_text().strip() == attempt.task_id
        config = json.loads((attempt.directory / "harbor-config.json").read_text())
        assert config["n_concurrent_trials"] == 1
        assert len(config["tasks"]) == 1
        intervals.append(tuple(map(float, (attempt.directory / "times").read_text().splitlines())))
    assert max(intervals[0][0], intervals[1][0]) < min(intervals[0][1], intervals[1][1])
    assert intervals[2][0] >= min(intervals[0][1], intervals[1][1])
    with pytest.raises(FileExistsError):
        asyncio.run(run_batch(**arguments, wall_timeout_seconds=5))


def test_timeout_interrupts_harbor_and_returns_evidence(tmp_path: Path, cli: Path) -> None:
    """Return a timeout and keep the log after requesting Harbor cleanup."""
    arguments = _arguments(tmp_path, cli, "slow")
    attempt, = asyncio.run(run_batch(**arguments, wall_timeout_seconds=1))
    assert attempt.state == "timeout"
    assert (attempt.directory / "stopped").is_file()
    assert (attempt.directory / "harbor.log").read_text().strip() == "slow"


def test_cancel_interrupts_active_harbor_process(tmp_path: Path, cli: Path) -> None:
    """Interrupt an active process before returning cancellation to the caller."""
    arguments = _arguments(tmp_path, cli, "slow")
    attempt_dir = tmp_path / "runs" / "measurement" / "vanilla" / "slow"

    async def cancel_active_job() -> None:
        """Wait for the subprocess handler to be ready and cancel its owner."""
        batch = asyncio.create_task(run_batch(**arguments, wall_timeout_seconds=10))
        async with asyncio.timeout(5):
            while not (attempt_dir / "times").exists():
                await asyncio.sleep(0.01)
        batch.cancel()
        with pytest.raises(asyncio.CancelledError):
            await batch

    asyncio.run(cancel_active_job())
    assert (attempt_dir / "stopped").is_file()


@pytest.mark.parametrize("export", [False, True])
def test_benchmark_command_reports_saved_results(tmp_path: Path, cli: Path, export: bool) -> None:
    """Exercise the entry point from profile selection through its compact run summary."""
    arguments = _arguments(tmp_path, cli, "first", "failure")
    root = Path(__file__).resolve().parents[2]
    tasks = arguments["task_paths"]
    output = tmp_path / "runs"
    export_flags = ["--export-langfuse"] if export else []
    environment = {
        key: value for key, value in os.environ.items()
        if not key.startswith("LANGFUSE_") and key not in {"CODEX_AUTH_JSON_PATH", "CODEX_HOME"}
    }
    completed = subprocess.run([
        sys.executable, str(root / "scripts" / "benchmark_run.py"),
        "--config", str(root / "config" / "benchmark_profiles.example.yaml"),
        "--profile", "baseline", "--run-id", "cli-smoke", "--output-dir", str(output),
        "--task", str(tasks[0]), "--task", str(tasks[1]), "--wall-timeout", "5", *export_flags,
    ], env=environment | {
        "PATH": f"{cli.parent}{os.pathsep}{os.environ['PATH']}",
        "CODEX_AUTH_JSON_PATH": str(tmp_path / "missing-auth.json"),
        "LANGFUSE_SECRET_KEY": "never-print-or-propagate",
        "TRACEPARENT": "00-" + "a" * 32 + "-" + "b" * 16 + "-01",
        "TRACESTATE": "unrelated=vendor",
    },
        capture_output=True, text=True, check=False, timeout=10)
    assert completed.returncode == 1, completed.stderr
    summary = json.loads(completed.stdout)
    assert summary["outcomes"] == {"failed": 1, "passed": 1}
    assert "never-print-or-propagate" not in completed.stdout + completed.stderr
    if export:
        assert summary["langfuse_export"] == {"first": "configuration_missing", "failure": "configuration_missing"}
    else:
        assert "langfuse_export" not in summary
    directory = output / "cli-smoke" / "baseline"
    assert Path(summary["result_directory"]) == directory
    results = [json.loads((directory / task.name / "result.json").read_text()) for task in tasks]
    assert len({result["trace_id"] for result in results}) == 2
    assert [result["verifier_result"]["status"] for result in results] == ["passed", "failed"]
    for task, result in zip(tasks, results, strict=True):
        task_dir = directory / task.name
        assert not (task_dir / "langfuse-secret-present").exists()
        trace_env = json.loads((task_dir / "trace-context.json").read_text())
        trace_id = trace_env["TRACEPARENT"].split("-")[1]
        assert trace_id == result["trace_id"] != "a" * 32
        assert "TRACESTATE" not in trace_env
        config = json.loads((task_dir / "harbor-config.json").read_text())
        assert trace_env["BENCHMARK_WORKFLOW_LOG"] == str(task_dir / "benchmark-workflow.jsonl")
        assert config["agents"][0]["env"] == trace_env | {"BENCHMARK_WORKFLOW_LOG": "/logs/agent/benchmark-workflow.jsonl"}


def test_export_wall_clock_deadline_keeps_saved_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Kill a stalled exporter without losing its input bundle or relaying stderr."""
    stalled = tmp_path / "stalled-exporter"
    stalled.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(30)\n", encoding="utf-8")
    stalled.chmod(0o700)
    bundle = tmp_path / "result.json"
    bundle.write_text('{"local":"result"}\n', encoding="utf-8")
    attempt = runner.HarborAttempt("task", tmp_path, "finished", 0, 1.0, "1" * 32, "2" * 16, 1)
    monkeypatch.setattr(runner.sys, "executable", str(stalled))
    monkeypatch.setattr(runner, "_EXPORT_TIMEOUT_SECONDS", 0.4)
    started = monotonic()
    assert runner.export_persisted_attempt(attempt, bundle, "model") == "timeout"
    assert monotonic() - started < 5
    assert json.loads(bundle.read_text()) == {"local": "result"}
