"""Follow one trace through an actual Harbor Docker and Codex task."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from benchmark_execution.codex_events import iter_event_objects
from benchmark_execution.models import BenchmarkResult
from benchmark_execution.workflow_events import WORKFLOW_LOG_NAME, workflow_trace_id

_ROOT = Path(__file__).resolve().parents[3]
_FOREIGN_TRACEPARENT = "00-1234567890abcdef1234567890abcdef-0123456789abcdef-01"
_WORKFLOW_COMPONENTS = {"edit.tracking", "edit.validation", "qa.attempt"}


def test_live_harbor_codex_trace_reaches_workflow_subprocesses(tmp_path: Path) -> None:
    """Run a prepared task that exercises foundation tools, edit tracking, validation and QA."""
    selected = os.getenv("HARBOR_TELEMETRY_TASK")
    if not selected:
        pytest.skip("set HARBOR_TELEMETRY_TASK to a task with a foundation image and workflow probe")
    assert any(os.getenv(name) for name in ("OPENAI_API_KEY", "CODEX_AUTH_JSON_PATH", "CODEX_FORCE_AUTH_JSON"))
    task = Path(selected).resolve()
    catalog = os.getenv("HARBOR_LIVE_PROFILES", str(_ROOT / "config" / "benchmark_profiles.example.yaml"))
    output = tmp_path / "runs"
    env = os.environ | {"TRACEPARENT": _FOREIGN_TRACEPARENT}
    completed = subprocess.run(
        [sys.executable, str(_ROOT / "scripts" / "benchmark_run.py"), "--config", catalog,
         "--profile", "foundation", "--task", str(task), "--output-dir", str(output), "--run-id", "live-telemetry"],
        cwd=_ROOT, env=env, capture_output=True, text=True, check=False, timeout=900,
    )
    attempt = output / "live-telemetry" / "foundation" / task.name
    assert completed.returncode == 0, f"see {attempt / 'harbor.log'}"
    bundle_path = attempt / "result.json"
    bundle = BenchmarkResult.model_validate_json(bundle_path.read_bytes())
    assert bundle.verifier_result.status == "passed"
    assert bundle.trace_id != workflow_trace_id(_FOREIGN_TRACEPARENT)
    assert bundle.usage_totals.input_tokens and bundle.usage_totals.output_tokens
    assert bundle.usage_totals.provenance

    (trial_config,) = (attempt / "harbor" / "trial").glob("*/config.json")
    agent_env = json.loads(trial_config.read_bytes())["agent"]["env"]
    parent = agent_env["TRACEPARENT"]
    assert workflow_trace_id(parent) == bundle.trace_id
    artifact = trial_config.parent / "agent" / WORKFLOW_LOG_NAME
    measurements = list(iter_event_objects(artifact))
    assert _WORKFLOW_COMPONENTS <= {entry["name"] for entry in measurements}, f"see {artifact}"
    assert all(entry["traceparent"] == parent for entry in measurements)
    assert all(entry["duration_ns"] > 0 for entry in measurements)
    components = {(entry.component, entry.source) for entry in bundle.component_breakdown}
    assert {(name, "benchmark.workflow_log") for name in _WORKFLOW_COMPONENTS} <= components
    assert ("harbor", "harbor.trial_result") in components
    assert any(event.kind == "retry" and event.component == "qa.attempt" and event.attempt == 2
               and event.status == "completed" for event in bundle.events)
    assert any(event.kind == "failure" and event.component == "qa.attempt" and event.attempt == 1
               for event in bundle.events)

    tools = {event.component for event in bundle.events if event.kind == "tool" and event.status == "completed"}
    assert {"semble", "read-code", "shell"} <= tools, f"see {bundle_path}"
    assert all(event.trace_id == bundle.trace_id for event in bundle.events)
