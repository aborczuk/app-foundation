"""Verify traced edit tracking through the hook's stdin and real state writes."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from benchmark_execution.models import TaskRunIdentity
from benchmark_execution.results import collect_result
from benchmark_execution.runner import HarborAttempt
from scripts.workflow_evidence import load_changed_paths, workflow_state_dir

_ROOT = Path(__file__).resolve().parents[2]
_TRACEPARENT = "00-11111111111111111111111111111111-2222222222222222-01"


@pytest.mark.parametrize("tracking_fails", [False, True])
def test_posttool_emits_trace_without_paths(tmp_path: Path, tracking_fails: bool) -> None:
    """Measure actual tracking writes and preserve the hook's exit and stdout."""
    repo = tmp_path / "repo"
    state = workflow_state_dir(repo)
    state.mkdir(parents=True)
    if tracking_fails:
        (state / "changed_paths.json").mkdir()
    artifact = tmp_path / "benchmark-workflow.jsonl"
    payload = {"tool_input": {"file_paths": ["private.py", "private.py", "../outside.py"]}}
    command = [
        sys.executable, "-c",
        "import sys; from pathlib import Path; from scripts import hook_posttool_edit_validation as hook; "
        "hook.ROOT = Path(sys.argv[1]); raise SystemExit(hook.main())",
        str(repo),
    ]
    process = subprocess.run(
        command, cwd=_ROOT, input=json.dumps(payload), text=True, capture_output=True, timeout=10, check=False,
        env=os.environ | {"BENCHMARK_WORKFLOW_LOG": str(artifact), "TRACEPARENT": _TRACEPARENT},
    )
    assert process.returncode == int(tracking_fails), process.stderr
    assert process.stdout == ""
    if not tracking_fails:
        assert load_changed_paths(repo) == ["private.py"]
    event = json.loads(artifact.read_text(encoding="utf-8"))
    assert event["name"] == "edit.tracking"
    assert event["traceparent"] == _TRACEPARENT
    assert event["duration_ns"] > 0
    assert event["attributes"] == {"changed_path_count": 1, "exit_code": int(tracking_fails)}
    identity = TaskRunIdentity(run_id="run", configuration_id="foundation", task_id="task", trace_id="1" * 32)
    bundle = collect_result(identity, HarborAttempt(identity.task_id, tmp_path, "finished", 0, 1, identity.trace_id))
    assert [item.component for item in bundle.component_breakdown] == ["edit.tracking"]
    assert [item.kind for item in bundle.events] == (["failure"] if tracking_fails else [])
