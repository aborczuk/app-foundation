"""Exercise command-agent completion with the real finalizer, files, and ledger."""

from __future__ import annotations

import json
import shutil
from functools import partial
from pathlib import Path

import pytest

from tests.unit.test_pipeline_driver import pipeline_driver
from tests.unit.test_plan_step import _write_contract, _write_feature, plan_step


@pytest.fixture
def command_workspace(monkeypatch, tmp_path: Path):
    """Redirect filesystem configuration while preserving real runtime operations."""
    source_root = pipeline_driver.REPO_ROOT
    for name in ("command-manifest.yaml", ".specify/command-manifest.yaml"):
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_root / name, destination)
    feature_dir, plan_file = _write_feature(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pipeline_driver, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(plan_step, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(
        plan_step, "_resolve_feature_paths",
        lambda _: (feature_dir, feature_dir / "spec.md", plan_file),
    )
    monkeypatch.setattr(
        pipeline_driver, "resolve_phase_state",
        partial(pipeline_driver.resolve_phase_state, feature_dir=feature_dir),
    )
    appended = pipeline_driver.append_requested_pipeline_event(
        feature_id="123", phase="specify",
        event_request={"event": "backlog_registered", "fields": {}},
    )
    assert appended["ok"], appended
    return feature_dir, plan_file


def _finalize_plan(plan_file: Path, correlation_id: str) -> dict:
    """Write representative agent-authored content and run the actual finalizer."""
    _write_contract(plan_file, duplicate=False)
    with plan_file.open("a", encoding="utf-8") as stream:
        stream.write(
            "\n## Design Slices\n\n### Slice PL-01 - Command completion\n"
            "- Estimate: 3\n- File/Symbol Seams: `scripts/pipeline_driver.py:main`\n"
            "- Implementation Directive: Consume the finalized command result.\n"
            "\n## Plan Completion Summary\n\nReady for tasking.\n"
        )
    return plan_step.finalize_plan("123", correlation_id)


def test_command_agent_finalizer_completion_advances_once(command_workspace, capsys) -> None:
    """Dispatch, finalize, validate, append once, then dispatch the next phase."""
    _, plan_file = command_workspace
    assert pipeline_driver.main(["--feature-id", "123", "--json"]) == 1
    dispatched = json.loads(capsys.readouterr().out)["step_result"]
    assert dispatched["direct_command"] == "/speckit.plan"
    correlation_id = dispatched["correlation_id"]
    assert _finalize_plan(plan_file, correlation_id)["ok"]
    completion_args = [
        "--feature-id", "123", "--phase", "plan",
        "--complete-command", correlation_id, "--json",
    ]
    assert pipeline_driver.main(completion_args) == 0
    completed = json.loads(capsys.readouterr().out)["step_result"]
    assert completed["correlation_id"] == correlation_id
    assert completed["artifact_validation"]["ok"]
    assert completed["pipeline_event_append"]["appended"]
    assert completed["pipeline_event"] == "plan_approved"
    assert pipeline_driver.main(completion_args) == 0
    repeated = json.loads(capsys.readouterr().out)["step_result"]
    assert repeated["pipeline_event_append"]["appended"] is False
    assert pipeline_driver.main(["--feature-id", "123", "--json"]) == 1
    following = json.loads(capsys.readouterr().out)["step_result"]
    assert following["direct_command"] == "/speckit.tasking"


def test_tasking_completion_validates_tasks_and_advances(command_workspace, capsys) -> None:
    """The tasking handoff validates its tasks artifact before recording completion."""
    feature_dir, plan_file = command_workspace
    _finalize_plan(plan_file, "run_123:plan")
    assert pipeline_driver.main([
        "--feature-id", "123", "--phase", "plan",
        "--complete-command", "run_123:plan", "--json",
    ]) == 0
    capsys.readouterr()
    tasks = feature_dir / "tasks.md"
    tasks.write_text("# Tasks\n\n- [ ] T001 Implement the feature\n", encoding="utf-8")
    result_dir = pipeline_driver.REPO_ROOT / ".speckit" / "runtime" / "tasking"
    result_dir.mkdir(parents=True, exist_ok=True)
    result = {
        "schema_version": "1.0.0", "ok": True, "exit_code": 0,
        "correlation_id": "run_123:tasking", "gate": None, "reasons": [],
        "error_code": None, "next_phase": "implement", "debug_path": None,
        "feature_dir": str(feature_dir), "tasks_artifact": str(tasks),
        "pipeline_event_request": {"event": "tasking_completed", "fields": {"task_count": 1, "story_count": 1}},
    }
    (result_dir / "run_123:tasking.json").write_text(json.dumps(result), encoding="utf-8")
    assert pipeline_driver.main([
        "--feature-id", "123", "--phase", "tasking",
        "--complete-command", "run_123:tasking", "--json",
    ]) == 0
    completed = json.loads(capsys.readouterr().out)["step_result"]
    assert completed["artifact_validation"]["artifact_path"] == str(tasks)
    assert completed["pipeline_event"] == "tasking_completed"


@pytest.mark.parametrize("damage", ["missing", "malformed", "correlation", "feature", "artifact"])
def test_command_agent_completion_rejects_invalid_results(
    command_workspace, capsys, damage: str
) -> None:
    """Incomplete or mismatched output must neither advance nor redispatch work."""
    _, plan_file = command_workspace
    correlation_id = "run_123:plan"
    result = _finalize_plan(plan_file, correlation_id)
    result_path = Path(result["debug_path"])
    if damage == "missing":
        result_path.unlink()
    elif damage == "malformed":
        result_path.write_text('{"exit_code": "oops"}', encoding="utf-8")
    elif damage == "artifact":
        plan_file.unlink()
    else:
        result["correlation_id" if damage == "correlation" else "feature_dir"] = "wrong"
        result_path.write_text(json.dumps(result), encoding="utf-8")
    assert pipeline_driver.main([
        "--feature-id", "123", "--phase", "plan",
        "--complete-command", correlation_id, "--json",
    ]) == 1
    blocked = json.loads(capsys.readouterr().out)["step_result"]
    assert blocked["gate"] == "artifact_validation"
    assert "direct_command" not in blocked
    state = pipeline_driver.resolve_phase_state("123")
    assert state["runnable_phase"] == "plan"


@pytest.mark.parametrize("extra", [[], ["--phase", "plan", "--dry-run"], ["--phase", "plan"]])
def test_command_completion_rejects_unsafe_arguments(extra: list[str]) -> None:
    """Reject completion without a phase, during dry-run, or with a path as ID."""
    with pytest.raises(SystemExit) as raised:
        pipeline_driver.main([
            "--feature-id", "123", "--complete-command", "../other", *extra,
        ])
    assert raised.value.code == 2
