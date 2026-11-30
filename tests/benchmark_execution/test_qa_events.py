"""Verify that real SpecKit QA attempts reach the benchmark bundle."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from benchmark_execution.models import TaskRunIdentity
from benchmark_execution.results import collect_result
from benchmark_execution.runner import HarborAttempt

_ROOT = Path(__file__).resolve().parents[2]
_TRACEPARENT = "00-11111111111111111111111111111111-2222222222222222-01"


def test_real_qa_reports_attempt_outcome_and_retry(tmp_path: Path) -> None:
    """Run failing then passing QA against real pytest evidence in an isolated repo."""
    script = tmp_path / "scripts" / "speckit_behavioral_qa.py"
    script.parent.mkdir()
    shutil.copyfile(_ROOT / "scripts" / script.name, script)
    feature = tmp_path / "specs" / "999-fixture"
    feature.mkdir(parents=True)
    (feature / "tasks.md").write_text(
        "## Phase one\n\n### Acceptance Criteria\n\n- Verify invoice totals\n\n- [ ] T001 Check totals\n",
        encoding="utf-8",
    )
    test_path = tmp_path / "tests" / "test_private_invoice.py"
    test_path.parent.mkdir()
    test_path.write_text(
        "import os\n\ndef test_invoice_totals():\n    assert os.environ['FIXTURE_ATTEMPT'] == '2'\n",
        encoding="utf-8",
    )
    payload = tmp_path / "payload.json"
    artifact = tmp_path / "benchmark-workflow.jsonl"
    env = os.environ | {
        "BENCHMARK_WORKFLOW_LOG": str(artifact), "TRACEPARENT": _TRACEPARENT, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
    }
    for attempt, expected in [(1, "FIX_REQUIRED"), (2, "PASS")]:
        payload.write_text(json.dumps({
            "feature_id": "999", "task_id": "T001", "attempt": attempt,
            "changed_files": [str(test_path.relative_to(tmp_path))],
        }), encoding="utf-8")
        process = subprocess.run(
            [sys.executable, str(script), "--payload-file", str(payload), "--json"],
            cwd=tmp_path, env=env | {"FIXTURE_ATTEMPT": str(attempt)},
            text=True, capture_output=True, timeout=20, check=False,
        )
        assert process.returncode == int(attempt == 1), process.stdout + process.stderr
        assert json.loads(process.stdout)["verdict"] == expected

    raw = artifact.read_text(encoding="utf-8")
    first, second = [json.loads(line) for line in raw.splitlines()]
    for event in (first, second):
        assert event["name"] == "qa.attempt" and event["traceparent"] == _TRACEPARENT
        assert event["duration_ns"] > 0
    assert first["attributes"] == {"attempt": 1, "verdict": "FIX_REQUIRED", "exit_code": 1}
    assert second["attributes"] == {"attempt": 2, "verdict": "PASS", "exit_code": 0}
    assert test_path.name not in raw
    identity = TaskRunIdentity(run_id="run", configuration_id="foundation", task_id="task", trace_id="1" * 32)
    result = collect_result(identity, HarborAttempt(identity.task_id, tmp_path, "finished", 0, 1, identity.trace_id))
    assert [(event.kind, event.attempt) for event in result.events] == [("failure", 1), ("retry", 2)]
