"""Verify Harbor's Docker lifecycle and optionally run real Codex comparisons."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from benchmark_execution.models import BenchmarkResult, TaskRunIdentity
from benchmark_execution.results import collect_result, write_result
from benchmark_execution.runner import HarborAttempt, _launch_attempt


def _docker_task(root: Path, name: str, reward: int, delay: int = 0) -> Path:
    """Create a tiny Harbor task with a Python verifier and no model credentials."""
    task = root / name
    (task / "environment").mkdir(parents=True)
    (task / "tests").mkdir()
    (task / "instruction.md").write_text("Smoke-test Harbor's Docker verifier.\n", encoding="utf-8")
    (task / "task.toml").write_text(
        'schema_version = "1.0"\n[environment]\ndocker_image = "python:3.12-slim"\n'
        '[verifier]\ntimeout_sec = 5\n[agent]\ntimeout_sec = 5\n',
        encoding="utf-8",
    )
    (task / "tests" / "test.sh").write_text(
        "#!/usr/bin/env python3\nfrom pathlib import Path\nfrom time import sleep\n"
        f"sleep({delay})\nPath('/logs/verifier/reward.txt').write_text('{reward}')\n",
        encoding="utf-8",
    )
    return task


def test_live_docker_verifier_and_timeout(tmp_path: Path) -> None:
    """Read genuine pass, fail, and time-limited Harbor outcomes in isolated directories."""
    if os.getenv("RUN_HARBOR_DOCKER") != "1":
        pytest.skip("set RUN_HARBOR_DOCKER=1 for real Harbor and Docker verification")
    from benchmark_execution.telemetry import benchmark_tracer

    executable = shutil.which("harbor")
    assert executable, "install the pinned Harbor CLI first"
    tasks = [
        _docker_task(tmp_path / "tasks", "verifier-pass", 1),
        _docker_task(tmp_path / "tasks", "verifier-fail", 0),
        _docker_task(tmp_path / "tasks", "verifier-timeout", 1, delay=30),
    ]
    batch = tmp_path / "runs" / "docker-smoke" / "nop"
    batch.mkdir(parents=True)
    config = {"job_name": "trial", "environment": {"type": "docker"}, "agents": [{"name": "nop"}]}

    async def exercise_docker() -> list[HarborAttempt]:
        """Run two isolated jobs concurrently and then verify a real verifier timeout."""
        with benchmark_tracer() as tracer:
            async def launch(task: Path) -> HarborAttempt:
                """Create a distinct task root around each direct Harbor smoke attempt."""
                with tracer.start_as_current_span("benchmark.task"):
                    return await _launch_attempt(executable, batch, config, {"path": str(task)}, 180)

            attempts = list(await asyncio.gather(*(launch(task) for task in tasks[:2])))
            attempts.append(await launch(tasks[2]))
        return attempts

    attempts = asyncio.run(exercise_docker())
    for attempt, expected in zip(attempts, ("passed", "failed", "timeout"), strict=True):
        identity = TaskRunIdentity(
            run_id="docker-smoke", configuration_id="nop", task_id=attempt.task_id, trace_id=attempt.trace_id,
        )
        result = collect_result(identity, attempt)
        assert result.verifier_result.status == expected, f"see {attempt.directory / 'harbor.log'}"
        assert write_result(result, attempt).is_file()


def test_live_codex_profile_variants(tmp_path: Path) -> None:
    """Compare live trial settings and verifier evidence across three profiles."""
    selected = os.getenv("HARBOR_LIVE_TASKS")
    if not selected:
        pytest.skip("set HARBOR_LIVE_TASKS to user-provided Harbor task directories")
    assert any(os.getenv(name) for name in ("OPENAI_API_KEY", "CODEX_AUTH_JSON_PATH", "CODEX_FORCE_AUTH_JSON")), (
        "Configure OpenAI or explicitly authorized Codex credentials for the live Harbor run"
    )
    tasks = [Path(path).resolve() for path in selected.split(os.pathsep)]
    root = Path(__file__).resolve().parents[3]
    catalog = os.getenv("HARBOR_LIVE_PROFILES", str(root / "config" / "benchmark_profiles.example.yaml"))
    output = tmp_path / "runs"
    task_arguments = [flag for path in tasks for flag in ("--task", str(path))]
    traces = set()
    expected_servers = {
        "baseline": set(),
        "foundation": {"semble", "codegraph", "codebase-lsp"},
        "foundation-minus-semble": {"codegraph", "codebase-lsp"},
    }
    controls = {}
    for profile, expected in expected_servers.items():
        completed = subprocess.run([
            sys.executable, str(root / "scripts" / "benchmark_run.py"),
            "--config", catalog, "--profile", profile, "--output-dir", str(output), "--run-id", "live-codex",
            *task_arguments,
        ], capture_output=True, text=True, check=False, timeout=3900)
        assert completed.returncode in (0, 1), completed.stderr
        directory = Path(json.loads(completed.stdout)["result_directory"])
        assert directory == output / "live-codex" / profile
        for task in tasks:
            attempt = directory / task.name
            result = BenchmarkResult.model_validate_json((attempt / "result.json").read_bytes())
            trial_paths = list((attempt / "harbor" / "trial").glob("*/result.json"))
            assert len(trial_paths) == 1, f"see {attempt / 'harbor.log'}"
            trial_path = trial_paths[0]
            evidence = json.loads(trial_path.read_text(), parse_float=Decimal)
            config = json.loads(trial_path.with_name("config.json").read_text())
            agent = config["agent"]
            assert evidence["agent_execution"]["finished_at"]
            assert evidence["agent_info"]["name"] == "codex"
            assert Path(evidence["task_id"]["path"]).resolve() == task
            assert {server["name"] for server in agent["mcp_servers"]} == expected
            settings = (
                agent["model_name"],
                agent["kwargs"]["reasoning_effort"],
                agent["override_timeout_sec"],
                config["verifier"],
            )
            assert settings == controls.setdefault(task, settings)
            assert result.configuration_id == profile and result.task_id == task.name
            rewards = (evidence.get("verifier_result") or {}).get("rewards")
            assert rewards and rewards["reward"] in {0, 1}, f"see {trial_path}"
            assert result.verifier_result.rewards == rewards
            assert result.verifier_result.status == ("passed" if rewards["reward"] == 1 else "failed")
            assert result.trace_id not in traces
            traces.add(result.trace_id)
