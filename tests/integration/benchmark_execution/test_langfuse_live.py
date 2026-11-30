"""Compare live Harbor outcomes through Langfuse's public read APIs."""

import base64
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.client import HTTPConnection, HTTPSConnection
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

import pytest

from benchmark_execution.langfuse_export import LangfuseSettings
from benchmark_execution.models import BenchmarkResult

_OBSERVATIONS = "/api/public/v2/observations"
_OBSERVATION_FIELDS = "core,basic,time,metadata,model,usage"
_SCORES = "/api/public/v3/scores"


def _query(settings: LangfuseSettings, path: str, **params: str) -> list[dict[str, Any]]:
    """Read an authenticated result page without following redirects."""
    endpoint = settings.endpoint
    connection_type = HTTPSConnection if endpoint.scheme == "https" else HTTPConnection
    connection = connection_type(endpoint.hostname or "", endpoint.port, timeout=5)
    credentials = base64.b64encode(f"{settings.public_key}:{settings.secret_key}".encode()).decode()
    try:
        connection.request("GET", f"{endpoint.path.rstrip('/')}{path}?{urlencode(params)}",
                           headers={"Authorization": f"Basic {credentials}"})
        with connection.getresponse() as response:
            assert response.status == 200, f"{path} HTTP {response.status}"
            return json.load(response)["data"]
    finally:
        connection.close()


def _run_profile(root: Path, catalog: str, task: Path, output: Path, run_id: str, profile: str) -> BenchmarkResult:
    """Run the production CLI and compare the local bundle with Harbor's verifier."""
    attempt = output / run_id / profile / task.name
    completed = subprocess.run([
        sys.executable, str(root / "scripts" / "benchmark_run.py"), "--config", catalog, "--profile", profile,
        "--output-dir", str(output), "--run-id", run_id, "--task", str(task), "--export-langfuse",
        "--wall-timeout", "840",
    ], capture_output=True, text=True, check=False, timeout=900)
    assert completed.returncode in (0, 1) and completed.stdout, f"see {attempt}"
    summary = json.loads(completed.stdout)
    assert summary["langfuse_export"] == {task.name: "accepted"}, f"see {attempt}"
    result = BenchmarkResult.model_validate_json((attempt / "result.json").read_bytes())
    trials = list((attempt / "harbor" / "trial").glob("*/result.json"))
    assert len(trials) == 1, f"see {attempt / 'harbor.log'}"
    evidence = json.loads(trials[0].read_text(encoding="utf-8"))
    rewards = (evidence.get("verifier_result") or {}).get("rewards")
    assert rewards and rewards["reward"] in (0, 1), f"see {trials[0]}"
    expected_status = "passed" if rewards["reward"] == 1 else "failed"
    assert result.verifier_result.status == expected_status
    assert result.verifier_result.rewards == rewards
    assert summary["outcomes"] == {expected_status: 1}
    assert completed.returncode == int(expected_status == "failed")
    return result


def _elapsed(observation: dict[str, Any]) -> float:
    """Calculate the stored duration from the observation interval."""
    return (datetime.fromisoformat(observation["endTime"]) - datetime.fromisoformat(observation["startTime"])
            ).total_seconds()


def _assert_trace(settings: LangfuseSettings, result: BenchmarkResult, root_observation: dict[str, Any],
                  output: Path) -> None:
    """Match the remote root, measured generation and verifier scores to the saved trial."""
    trace_id = result.trace_id
    assert trace_id and root_observation["traceId"] == trace_id
    attempt = output / result.run_id / result.configuration_id / result.task_id
    harbor = json.loads((attempt / "harbor-config.json").read_text(encoding="utf-8"))
    _, propagated_trace, propagated_span, _ = harbor["agents"][0]["env"]["TRACEPARENT"].split("-")
    assert propagated_trace == trace_id and root_observation["id"] == propagated_span
    assert root_observation["sessionId"] == result.run_id
    metadata = root_observation["metadata"]
    assert {key: metadata[key] for key in ("run_id", "task_id", "configuration_id")} == {
        "run_id": result.run_id, "task_id": result.task_id, "configuration_id": result.configuration_id,
    }
    assert _elapsed(root_observation) == pytest.approx(result.wall_clock_seconds, abs=0.01)

    observations = _query(settings, _OBSERVATIONS, fields=_OBSERVATION_FIELDS, traceId=trace_id)
    phases = {item["name"]: item for item in observations if item["parentObservationId"] == propagated_span}
    for phase in ("environment_setup", "agent_setup", "agent_execution", "verifier"):
        component = next(item for item in result.component_breakdown if item.component == "harbor" and item.phase == phase)
        assert _elapsed(phases[phase]) == pytest.approx(component.elapsed_seconds, abs=0.01)
    agent = phases["agent_execution"]
    assert [item["id"] for item in observations if item["type"] == "GENERATION"] == [agent["id"]]
    totals = result.usage_totals
    assert totals.input_tokens is not None and totals.input_tokens > 0
    assert agent["usageDetails"]["input"] == totals.input_tokens
    assert agent["usageDetails"]["output"] == totals.output_tokens
    assert agent["metadata"].get("attributes.benchmark.cached_input_tokens") == totals.cached_input_tokens
    if totals.cost_usd is not None:
        assert agent["costDetails"]["total"] == pytest.approx(float(totals.cost_usd), abs=1e-9)


def _assert_comparison(settings: LangfuseSettings, output: Path, run_id: str, task_id: str,
                       results: list[BenchmarkResult]) -> None:
    """Read both traces in one remote session and check their distinct verifier scores."""
    traces = {result.trace_id: result for result in results}
    assert len(traces) == 2 and None not in traces
    deadline = time.monotonic() + 75
    while True:
        roots = {item["traceId"]: item for item in
                 _query(settings, _OBSERVATIONS, fields=_OBSERVATION_FIELDS, sessionId=run_id)
                 if item["name"] == "benchmark.task"}
        scores = {trace: _query(settings, _SCORES, fields="subject", traceId=trace) for trace in traces if trace}
        if roots.keys() == traces.keys() and all(len(items) >= 2 for items in scores.values()):
            break
        assert time.monotonic() < deadline, f"Langfuse observations or scores missing for {run_id}"
        time.sleep(2)

    for trace, result in traces.items():
        assert trace and result.task_id == task_id and result.run_id == run_id
        _assert_trace(settings, result, roots[trace], output)
        assert all(item["subject"] == {"kind": "trace", "id": trace} for item in scores[trace])
        assert {item["name"]: item["value"] for item in scores[trace]} == {
            "verifier.status": result.verifier_result.status,
            **{f"verifier.{name}": float(value) for name, value in result.verifier_result.rewards.items()},
        }


def test_live_langfuse_profile_comparison(tmp_path: Path) -> None:
    """Run the same Docker task under two profiles and compare measured records in Langfuse."""
    selected = os.getenv("HARBOR_LANGFUSE_TASK")
    if not selected:
        pytest.skip("set HARBOR_LANGFUSE_TASK to a local Harbor task with a binary reward")
    settings = LangfuseSettings.from_environment(os.environ)
    root = Path(__file__).resolve().parents[3]
    catalog = os.getenv("HARBOR_LIVE_PROFILES", str(root / "config" / "benchmark_profiles.example.yaml"))
    task = Path(selected).resolve()
    output = tmp_path / "runs"
    run_id = f"live-langfuse-{uuid4().hex}"
    with ThreadPoolExecutor(max_workers=2) as workers:
        jobs = [workers.submit(_run_profile, root, catalog, task, output, run_id, profile)
                for profile in ("baseline", "foundation")]
        results = [job.result() for job in jobs]
    _assert_comparison(settings, output, run_id, task.name, results)
