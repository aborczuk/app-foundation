"""Exercise scheduling and process cleanup with a local CLI test double."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

from benchmark_execution.config import ProfileCatalog
from benchmark_execution.runner import run_batch


@pytest.fixture
def cli(tmp_path: Path) -> Path:
    """Provide a predictable subprocess that can finish or handle an interrupt."""
    executable = tmp_path / "harbor"
    executable.write_text(f"#!{sys.executable}\n" + """
import json
import signal
import sys
import time
from pathlib import Path

if sys.argv[1:] == ["--version"]:
    print("0.27.0")
    raise SystemExit(0)

config = json.loads(Path(sys.argv[sys.argv.index("--config") + 1]).read_text())
task = Path(config["tasks"][0]["path"]).name

def stop(*_):
    Path("stopped").touch()
    raise SystemExit(130)

signal.signal(signal.SIGINT, stop)
Path("times").write_text(str(time.monotonic()))
print(task, flush=True)
time.sleep(30 if task == "slow" else 0.25)
with Path("times").open("a") as handle:
    handle.write(f"\\n{time.monotonic()}")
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
