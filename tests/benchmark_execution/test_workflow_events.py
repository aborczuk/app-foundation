"""Verify workflow measurements against real validator subprocesses."""

import json
import sys
from pathlib import Path

import pytest

from scripts import edit_code


@pytest.mark.parametrize("exit_code", [0, 3])
def test_edit_validation_records_executed_commands_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exit_code: int
) -> None:
    """Record real command results without exposing arguments or duplicating cached checks."""
    monkeypatch.setattr(edit_code, "REPO_ROOT", tmp_path)
    artifact = tmp_path / "workflow.jsonl"
    traceparent = "00-11111111111111111111111111111111-2222222222222222-01"
    monkeypatch.setenv("BENCHMARK_WORKFLOW_LOG", str(artifact))
    monkeypatch.setenv("TRACEPARENT", traceparent)
    (tmp_path / "source.py").write_text("value = 1\n", encoding="utf-8")

    validator = {
        "validator_id": "ruff",
        "label": "ruff_check",
        "command": [sys.executable, "-c", f"raise SystemExit({exit_code})", "fixture-private-arg"],
        "paths": ["source.py"],
        "selectors": ["source.py"],
    }
    assert edit_code._run_validator_with_evidence(**validator) == exit_code
    if exit_code == 0:
        assert edit_code._run_validator_with_evidence(**validator) == 0

    (line,) = artifact.read_text(encoding="utf-8").splitlines()
    event = json.loads(line)
    assert event["name"] == "edit.validation"
    assert event["traceparent"] == traceparent
    assert event["started_at_unix_ns"] > 0
    assert event["duration_ns"] > 0
    assert event["attributes"] == {"validator": "ruff", "exit_code": exit_code}
    assert "fixture-private-arg" not in line
