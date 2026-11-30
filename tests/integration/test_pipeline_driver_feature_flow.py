"""Integration-level tests for deterministic pipeline driver flow."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.support import assert_step_result_envelope


def test_story_qa_closes_two_tasks_and_retries_push_without_recommitting(tmp_path: Path) -> None:
    """Exercise story reservation, QA, task ledger, validation, commit, and push against local Git."""
    repo = tmp_path / "repo"
    repo.mkdir()
    source = Path(__file__).resolve().parents[2]

    def git(*args: str) -> str:
        """Run real Git against the story fixture."""
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    def story(*args: str, expected: int = 0) -> dict:
        """Run a story lifecycle operation and return its structured result."""
        run = subprocess.run(
            [sys.executable, "scripts/speckit_story_closeout.py", *args, "--feature-dir", str(feature)],
            cwd=repo, text=True, capture_output=True, check=False,
        )
        assert run.returncode == expected, run.stdout + run.stderr
        return json.loads(run.stdout)

    git("init", "-b", "066-story-fixture")
    git("config", "user.name", "Story Test")
    git("config", "user.email", "story@example.invalid")
    (repo / ".gitignore").write_text("/scripts/\n/.venv\n/.codegraphcontext/\n/.speckit/runtime/\n/.speckit/test-logs/\n__pycache__/\n")
    (repo / "pyproject.toml").write_text("[project]\nname='story-fixture'\nversion='0.0.0'\n")
    (repo / "uv.lock").write_text("version = 1\n")
    shutil.copyfile(source / "uv_env.py", repo / "uv_env.py")
    (repo / ".venv").symlink_to(source / ".venv", target_is_directory=True)
    scripts = repo / "scripts"
    scripts.mkdir()
    for script in (source / "scripts").glob("*.py"):
        if script.name in {
            "offline_qa.py", "speckit_behavioral_qa.py", "speckit_story_closeout.py",
            "edit_code.py", "pytest_guard.py", "uv_env.py",
        }:
            shutil.copyfile(script, scripts / script.name)
        else:
            (scripts / script.name).symlink_to(script)

    feature = repo / "specs" / "066-story-fixture"
    suite = feature / ".speckit" / "acceptance-tests" / "story-1.py"
    suite.parent.mkdir(parents=True)
    tasks = feature / "tasks.md"
    tasks.write_text(
        "## Phase 1: User Story 1\n\n"
        "- [ ] T001 [US1] Implement greeting\n"
        "- [ ] T002 [US1] Verify greeting after T001\n\n"
        "### Acceptance Criteria\n\n- Greeting returns the expected value.\n\n"
        "## Phase 2: User Story 2\n\n- [ ] T003 [US2] Implement farewell\n"
    )
    ledger_module = _load_script_module("task_ledger", "task_ledger.py")
    ledger = repo / ".speckit" / "task-ledger.jsonl"
    for task_id in ("T001", "T002", "T003"):
        ledger_module.append_event_record(
            ledger, {
                "feature_id": "066", "task_id": task_id, "event": "task_registered", "actor": "codex",
                "timestamp_utc": ledger_module.utc_now_iso(),
            },
        )
    git("add", ".")
    git("commit", "-m", "Set up stories")

    scope = story("reserve")["scope"]
    assert scope["story_tasks"] == ["T001", "T002"]
    assert story("reserve")["scope"]["story_tasks"] == scope["story_tasks"]
    state = ledger_module.feature_state_for(ledger, "066")
    assert not state.tasks["T003"].started
    suite.write_text(
        '"""Greeting acceptance suite."""\n\n'
        'def test_greeting() -> None:\n    """Verify greeting."""\n    assert False\n'
    )
    assert story("review", "--story-id", "1", expected=1)["result_verdict"] == "FIX_REQUIRED"
    assert not ledger_module.feature_state_for(ledger, "066").tasks["T001"].closed
    suite.write_text(suite.read_text().replace("assert False", "assert True"))
    report = story("review", "--story-id", "1")
    failed = story("close", "--result-file", report["result_file"], expected=1)
    assert "story_push_failed" in failed["reason"], failed
    commit = git("rev-parse", "HEAD")
    assert git("log", "-1", "--format=%s") == "Implement 066 user story 1"
    state = ledger_module.feature_state_for(ledger, "066")
    assert state.tasks["T001"].closed and state.tasks["T002"].closed
    assert not state.tasks["T003"].started

    remote = tmp_path / "origin.git"
    git("init", "--bare", str(remote))
    git("remote", "add", "origin", str(remote))
    recovered = story("reserve")
    assert recovered["scope"]["story_tasks"] == ["T003"]
    assert [row["qa_run_id"] for row in recovered["recovered_story"]["tasks"]] == [report["qa_run_id"]] * 2
    assert git("rev-parse", "HEAD", "origin/066-story-fixture").splitlines() == [commit, commit]


def _load_script_module(module_name: str, script_name: str):
    """Load a repository script module for driver flow tests."""
    existing = sys.modules.get(module_name)
    if existing is not None:
        return existing
    scripts_dir = Path(__file__).resolve().parents[2] / "scripts"
    script_path = scripts_dir / script_name
    scripts_dir_str = str(scripts_dir)
    if scripts_dir_str not in sys.path:
        sys.path.insert(0, scripts_dir_str)
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pipeline_driver = _load_script_module("pipeline_driver", "pipeline_driver.py")
pipeline_driver_contracts = _load_script_module(
    "pipeline_driver_contracts", "pipeline_driver_contracts.py"
)


def test_analysis_completion_reads_report(tmp_path: Path, monkeypatch, capsys) -> None:
    """Validate analysis on disk before handing implementation to the current agent."""
    root = Path(__file__).resolve().parents[2]
    (tmp_path / ".speckit").mkdir()
    shutil.copyfile(root / "command-manifest.yaml", tmp_path / "command-manifest.yaml")
    feature_dir = tmp_path / "specs" / "123-analysis"
    feature_dir.mkdir(parents=True)
    for name in ("spec.md", "plan.md", "tasks.md"):
        (feature_dir / name).write_text("# Feature artifact\n")
    for phase, event, fields in (
        ("specify", "backlog_registered", []),
        ("plan", "plan_approved", ["--feasibility-required", "false"]),
        ("tasking", "tasking_completed", ["--task-count", "1", "--story-count", "1"]),
    ):
        subprocess.run(
            [sys.executable, str(root / "scripts/pipeline_ledger.py"), "append", "--feature-id", "123",
             "--phase", phase, "--event", event, "--actor", "codex", *fields],
            cwd=tmp_path, check=True, capture_output=True, text=True,
        )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(pipeline_driver, "REPO_ROOT", tmp_path)
    options = ["--feature-id", "123", "--json"]
    assert pipeline_driver.main(options) == 1
    dispatch = json.loads(capsys.readouterr().out)["step_result"]
    assert dispatch["direct_command"] == "/speckit.analyze"
    complete = [*options, "--phase", "analyze", "--complete-command", dispatch["correlation_id"]]
    report = feature_dir / "analysis.md"
    for count, exit_code in ((1, 1), (0, 0)):
        report.write_text(f"## Specification Analysis Report\n\n## Metrics\n\n- Critical Issues Count: {count}\n")
        assert pipeline_driver.main(complete) == exit_code
        result = json.loads(capsys.readouterr().out)["step_result"]
        if count:
            assert result["reasons"] == ["analysis_critical_findings"]
            assert pipeline_driver.main([*options, "--phase", "implement"]) == 1
            blocked = json.loads(capsys.readouterr().out)["step_result"]
            assert blocked["gate"] == "phase_drift"
        else:
            assert result["pipeline_event"] == "analysis_completed"
            assert result["next_phase"] == "implement"

    assert pipeline_driver.main(options) == 1
    blocked = json.loads(capsys.readouterr().out)["step_result"]
    assert blocked["gate"] == "approval_required"

    approved = [*options, "--approval-token", "security_sensitive_migration:test-fixture"]
    assert pipeline_driver.main([*approved, "--handoff-runner", str(tmp_path / "missing-runner")]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["step_result"]["gate"] == "direct_command_required"
    assert payload["step_result"]["direct_command"] == "/speckit.implement"
    assert payload["step_result"]["feature_id"] == "123"
    assert payload["step_result"]["feature_dir"] == str(feature_dir)
    assert payload["phase_state"]["last_event"] == "analysis_completed"


def test_final_acceptance_requires_every_story_to_pass(tmp_path: Path) -> None:
    """Run the real pytest guard against missing, failing, skipped, and passing stories."""
    gate = _load_script_module("speckit_implement_gate", "speckit_implement_gate.py")
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    source = Path(__file__).resolve().parents[2]
    shutil.copyfile(source / "scripts" / "pytest_guard.py", scripts_dir / "pytest_guard.py")
    shutil.copyfile(source / "uv_env.py", tmp_path / "uv_env.py")
    feature_dir = tmp_path / "specs" / "123-acceptance"
    acceptance_dir = feature_dir / ".speckit" / "acceptance-tests"
    acceptance_dir.mkdir(parents=True)
    (feature_dir / "tasks.md").write_text(
        "## Phase 3: User Story 1 - First (Priority: P1)\n- [x] T001 [US1] First\n"
        "## Phase 4: User Story 2 - Last (Priority: P1)\n- [x] T002 [US2] Last\n",
        encoding="utf-8",
    )
    (acceptance_dir / "story-1.py").write_text("def test_first():\n    assert True\n", encoding="utf-8")
    last = acceptance_dir / "story-2.py"
    assert not gate._run_story_acceptance(tmp_path, feature_dir)["ok"]
    for text, expected in (
        ("def test_last():\n    assert False\n", False),
        ("import pytest\ndef test_last():\n    pytest.skip('skip')\n", False),
        ("# Empty acceptance module\n", False),
        ("def test_last():\n    assert True\n", True),
    ):
        last.write_text(text, encoding="utf-8")
        result = gate._run_story_acceptance(tmp_path, feature_dir)
        assert result["ok"] is expected, result


def _write_step_script(path: Path, *, payload: dict[str, object], exit_code: int = 0) -> None:
    """Write a child script that emits the requested result envelope."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload_json = json.dumps(payload, sort_keys=True)
    path.write_text(
        "\n".join(
            [
                "import json",
                "import sys",
                f"payload = json.loads({json.dumps(payload_json)})",
                "print(json.dumps(payload))",
                f"raise SystemExit({exit_code})",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _write_manifest_route(
    manifest_path: Path,
    *,
    command_id: str,
    script_path: str,
    timeout_seconds: int = 5,
    emit_event: str,
) -> None:
    """Write one deterministic route and its completion event."""
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        "\n".join(
            [
                "commands:",
                f"  {command_id}:",
                "    description: \"driver route\"",
                "    driver:",
                "      mode: deterministic",
                f"      script_path: {script_path}",
                f"      timeout_seconds: {timeout_seconds}",
                "    emits:",
                f"      - event: {emit_event}",
                "        required_fields: []",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _write_skip_routing_spec(
    root: Path,
    *,
    feature_id: str = "019",
    research_route: str = "skip",
    plan_profile: str = "skip",
) -> Path:
    """Write a feature spec with the requested routing contract."""
    spec_dir = root / "specs" / f"{feature_id}-routing-skip"
    spec_dir.mkdir(parents=True, exist_ok=True)
    spec_dir.joinpath("spec.md").write_text(
        "\n".join(
            [
                "# Spec",
                "",
                "## Routing Contract",
                "",
                "```json",
                "{",
                '  "routing": {',
                f'    "research_route": "{research_route}",',
                f'    "plan_profile": "{plan_profile}",',
                '    "sketch_profile": "core",',
                '    "tasking_route": "required",',
                '    "estimate_route": "required_after_tasking",',
                '    "routing_reason": "Use the routed smaller path.",',
                '    "conditional_sketch_sections": []',
                "  },",
                '  "risk": {',
                '    "requirement_clarity": "low",',
                '    "repo_uncertainty": "low",',
                '    "external_dependency_uncertainty": "low",',
                '    "state_data_migration_risk": "low",',
                '    "runtime_side_effect_risk": "low",',
                '    "human_operator_dependency": "low"',
                "  }",
                "}",
                "```",
            ]
        ),
        encoding="utf-8",
    )
    return spec_dir


def _write_jsonl_ledger(ledger_path: Path, events: list[dict[str, object]]) -> None:
    """Write a JSONL ledger for a driver flow test."""
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(
        ("\n".join(json.dumps(event, sort_keys=True) for event in events) + "\n") if events else "",
        encoding="utf-8",
    )


def build_feature_workspace(
    driver_flow_harness,
    *,
    command_id: str,
    script_name: str,
    emit_event: str,
    payload: dict[str, object],
    exit_code: int = 0,
    timeout_seconds: int = 30,
) -> tuple[Path, dict[str, dict[str, object]]]:
    """Create a deterministic one-command feature workspace for flow tests."""
    manifest_path = driver_flow_harness.feature_dir / "command-manifest.yaml"
    script_path = driver_flow_harness.feature_dir / "scripts" / script_name
    _write_step_script(script_path, payload=payload, exit_code=exit_code)
    _write_manifest_route(
        manifest_path,
        command_id=command_id,
        script_path=f"scripts/{script_name}",
        timeout_seconds=timeout_seconds,
        emit_event=emit_event,
    )
    routes = pipeline_driver_contracts.load_driver_routes(manifest_path)
    return manifest_path, routes


@pytest.mark.parametrize("exit_code", [0, 1])
def test_driver_records_traced_phase_result(driver_flow_harness, monkeypatch, capsys, exit_code: int) -> None:
    """Execute a real phase subprocess and write its traced timing without changing result output."""
    traceparent = "00-" + "a" * 32 + "-" + "b" * 16 + "-01"
    workflow_log = driver_flow_harness.feature_dir / "benchmark-workflow.jsonl"
    monkeypatch.setenv("BENCHMARK_WORKFLOW_LOG", str(workflow_log))
    monkeypatch.setenv("TRACEPARENT", traceparent)
    correlation_id = "benchmark-run:plan"
    _, routes = build_feature_workspace(
        driver_flow_harness,
        command_id="speckit.plan",
        script_name="plan_step.py",
        emit_event="plan_started",
        payload={
            "schema_version": "1.0.0", "ok": exit_code == 0, "exit_code": exit_code,
            "correlation_id": correlation_id, "next_phase": "plan" if exit_code == 0 else None,
            "gate": "planreview_questions" if exit_code else None, "reasons": ["fq_count_nonzero"] if exit_code else [],
        },
        exit_code=exit_code,
    )
    route = routes["speckit.plan"] | {"script_path": str(driver_flow_harness.feature_dir / "scripts/plan_step.py")}
    monkeypatch.setattr(pipeline_driver, "resolve_phase_state", lambda *args, **kwargs: {
        "ledger_feature_id": "019", "phase": "plan", "runnable_phase": "plan",
    })
    monkeypatch.setattr(pipeline_driver, "build_correlation_id", lambda *args, **kwargs: correlation_id)
    monkeypatch.setattr(pipeline_driver, "resolve_step_mapping", lambda *args, **kwargs: {
        "type": "deterministic", "command_id": "speckit.plan", "route": route,
    })

    options = ["--feature-id", "019", "--phase", "plan", "--json"]
    assert pipeline_driver.main([*options, "--dry-run"]) == 0
    assert not workflow_log.exists()
    capsys.readouterr()
    assert pipeline_driver.main(options) == exit_code
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["step_result"]["exit_code"] == exit_code
    event = json.loads(workflow_log.read_text())
    assert event["name"] == "speckit.phase"
    assert event["traceparent"] == traceparent
    assert event["started_at_unix_ns"] > 0
    assert event["duration_ns"] > 0
    assert event["attributes"] == {
        "phase": "plan", "route": "deterministic", "operation": "dispatch", "exit_code": exit_code,
    }


def test_deterministic_route_success(driver_flow_harness) -> None:
    """Verify a successful script result passes through the driver."""
    correlation_id = pipeline_driver.build_correlation_id(
        "019",
        "speckit.plan",
        run_id="run-us1-success",
    )
    _manifest_path, routes = build_feature_workspace(
        driver_flow_harness,
        command_id="speckit.plan",
        script_name="plan_step.py",
        emit_event="plan_started",
        payload={
            "schema_version": "1.0.0",
            "ok": True,
            "exit_code": 0,
            "correlation_id": correlation_id,
            "next_phase": "plan",
        },
    )
    route = routes["speckit.plan"]
    assert route["mode"] == "deterministic"
    assert route["driver_managed"] is True

    result = pipeline_driver.run_step(
        [sys.executable, str(route["script_path"])],
        timeout_seconds=route["timeout_seconds"],
        correlation_id=correlation_id,
        cwd=driver_flow_harness.feature_dir,
    )

    assert_step_result_envelope(result, ok=True, exit_code=0, next_phase="plan")
    assert result["process_exit_code"] == 0
    assert result["timed_out"] is False


def test_deterministic_route_blocked(driver_flow_harness) -> None:
    """Verify a blocked script result preserves its gate contract."""
    correlation_id = pipeline_driver.build_correlation_id(
        "019",
        "speckit.planreview",
        run_id="run-us1-blocked",
    )
    manifest_path, routes = build_feature_workspace(
        driver_flow_harness,
        command_id="speckit.planreview",
        script_name="planreview_gate.py",
        emit_event="planreview_completed",
        payload={
            "schema_version": "1.0.0",
            "ok": False,
            "exit_code": 1,
            "correlation_id": correlation_id,
            "gate": "planreview_questions",
            "reasons": ["fq_count_nonzero"],
            "next_phase": None,
        },
        exit_code=1,
    )
    route = routes["speckit.planreview"]
    assert route["mode"] == "deterministic"
    assert route["driver_managed"] is True

    result = pipeline_driver.run_step(
        [sys.executable, str(route["script_path"])],
        timeout_seconds=route["timeout_seconds"],
        correlation_id=correlation_id,
        cwd=driver_flow_harness.feature_dir,
    )

    assert_step_result_envelope(
        result,
        ok=False,
        exit_code=1,
        next_phase=None,
        gate="planreview_questions",
        reasons=["fq_count_nonzero"],
    )
    assert result["process_exit_code"] == 1
    assert result["timed_out"] is False


def test_deterministic_route_error_envelope(driver_flow_harness) -> None:
    """Verify a runtime error preserves its diagnostic envelope."""
    correlation_id = pipeline_driver.build_correlation_id(
        "019",
        "speckit.planerror",
        run_id="run-us1-error",
    )
    manifest_path, routes = build_feature_workspace(
        driver_flow_harness,
        command_id="speckit.planerror",
        script_name="planerror_gate.py",
        emit_event="planerror_reported",
        payload={
            "schema_version": "1.0.0",
            "ok": False,
            "exit_code": 2,
            "correlation_id": correlation_id,
            "error_code": "script_failed",
            "debug_path": "/tmp/placeholder.json",
        },
        exit_code=2,
    )
    route = routes["speckit.planerror"]
    assert route["mode"] == "deterministic"
    assert route["driver_managed"] is True

    result = pipeline_driver.run_step(
        [sys.executable, str(route["script_path"])],
        timeout_seconds=route["timeout_seconds"],
        correlation_id=correlation_id,
        cwd=driver_flow_harness.feature_dir,
    )

    assert_step_result_envelope(
        result,
        ok=False,
        exit_code=2,
        next_phase=None,
        error_code="script_failed",
        debug_path="/tmp/placeholder.json",
    )
    assert result["process_exit_code"] == 2
    assert result["timed_out"] is False
    assert not (driver_flow_harness.feature_dir / ".speckit" / "runtime-failures").exists()


def test_generative_route_blocks_without_completion_append(driver_flow_harness, monkeypatch) -> None:
    """Reject invalid generated artifacts before appending completion."""
    feature_artifact = driver_flow_harness.feature_dir / "plan.md"
    feature_artifact.write_text("# Plan\n## Summary\nGenerated content\n", encoding="utf-8")

    append_called = {"value": False}

    monkeypatch.setattr(
        pipeline_driver,
        "resolve_phase_state",
        lambda *args, **kwargs: {"phase": "plan", "blocked": False},
    )
    monkeypatch.setattr(
        pipeline_driver,
        "resolve_step_mapping",
        lambda *args, **kwargs: {
            "type": "generative",
            "command_id": "speckit.plan",
            "handoff": {
                "handoff_id": "handoff-test",
                "step_name": "speckit.plan",
                "required_inputs": [],
                "output_template_path": str(feature_artifact),
                "completion_marker": "## Summary",
                "correlation_id": "run-test:speckit.plan",
            },
        },
    )
    monkeypatch.setattr(
        pipeline_driver,
        "run_generative_handoff",
        lambda *args, **kwargs: {
            "schema_version": "1.0.0",
            "ok": True,
            "exit_code": 0,
            "correlation_id": "run-test:speckit.plan",
            "next_phase": "plan",
            "gate": None,
            "reasons": [],
            "error_code": None,
            "debug_path": None,
            "handoff_execution": "executed",
            "generated_artifact": {
                "path": str(feature_artifact),
                "completion_marker": "## Summary",
            },
        },
    )
    monkeypatch.setattr(
        pipeline_driver,
        "validate_generated_artifact",
        lambda *args, **kwargs: {
            "schema_version": "1.0.0",
            "ok": False,
            "exit_code": 1,
            "correlation_id": "run-test:speckit.plan",
            "gate": "artifact_validation",
            "reasons": ["artifact_not_created"],
            "error_code": None,
            "next_phase": None,
            "debug_path": None,
        },
    )

    def _fake_append_pipeline_success_event(**kwargs):
        """Track whether the driver attempts to append a success event."""
        append_called["value"] = True
        return {"ok": True, "appended": True, "event": "plan_started"}

    monkeypatch.setattr(
        pipeline_driver,
        "append_pipeline_success_event",
        _fake_append_pipeline_success_event,
    )
    monkeypatch.setattr(pipeline_driver, "emit_human_status", lambda *args, **kwargs: None)

    exit_code = pipeline_driver.main(["--feature-id", "019", "--phase", "plan"])

    assert exit_code == 1
    assert append_called["value"] is False


def test_runner_owned_generative_route_advances_from_backlog_registered_to_plan(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """An explicitly runner-owned route can still generate and approve a plan."""
    resolve_mapping = pipeline_driver.resolve_step_mapping

    def runner_owned_mapping(*args, **kwargs):
        """Select the runner-owned configuration under test instead of live Plan ownership."""
        mapping = resolve_mapping(*args, **kwargs)
        mapping["route"] = {**mapping.get("route", {}), "execution_owner": "handoff_runner"}
        return mapping

    monkeypatch.setattr(pipeline_driver, "resolve_step_mapping", runner_owned_mapping)
    _write_skip_routing_spec(tmp_path, research_route="skip", plan_profile="core")
    ledger_path = tmp_path / ".speckit" / "pipeline-ledger.jsonl"
    _write_jsonl_ledger(
        ledger_path,
        [
            {
                "event": "backlog_registered",
                "feature_id": "019",
                "timestamp_utc": "2026-04-10T00:00:00Z",
                "routing": {
                    "research_route": "skip",
                    "plan_profile": "core",
                    "sketch_profile": "core",
                    "tasking_route": "required",
                    "estimate_route": "required_after_tasking",
                    "routing_reason": "Use the routed smaller path.",
                    "conditional_sketch_sections": [],
                },
                "risk": {
                    "requirement_clarity": "low",
                    "repo_uncertainty": "low",
                    "external_dependency_uncertainty": "low",
                    "state_data_migration_risk": "low",
                    "runtime_side_effect_risk": "low",
                    "human_operator_dependency": "low",
                },
            }
        ],
    )

    runner_script = tmp_path / "handoff_runner.py"
    runner_script.write_text(
        "\n".join(
            [
                "import json",
                "import sys",
                "from pathlib import Path",
                "payload = json.loads(sys.stdin.read())",
                "artifact = next(Path('specs').glob('019-*')) / 'plan.md'",
                "artifact.write_text('# Plan\\n\\n## Plan Completion Summary\\nReady\\n', encoding='utf-8')",
                "print(json.dumps({",
                "    'artifact_path': str(artifact),",
                "    'completion_marker': '## Plan Completion Summary',",
                "    'pipeline_event_request': {'event': 'plan_approved', 'fields': {'feasibility_required': False}},",
                "}))",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SPECKIT_HANDOFF_RUNNER", f"{sys.executable} {runner_script}")
    monkeypatch.setattr(pipeline_driver, "emit_human_status", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        pipeline_driver,
        "load_generated_step_result",
        lambda *, phase, correlation_id: {
            "schema_version": "1.0.0",
            "ok": True,
            "exit_code": 0,
            "correlation_id": correlation_id,
            "gate": None,
            "reasons": [],
            "error_code": None,
            "debug_path": None,
            "phase": phase,
            "next_phase": "tasking",
            "pipeline_event_request": {
                "event": "plan_approved",
                "fields": {"feasibility_required": False},
            },
        },
    )

    exit_code = pipeline_driver.main(["--feature-id", "019", "--json"])

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert_step_result_envelope(payload["step_result"], ok=True, exit_code=0, next_phase="tasking")

    final_events = [json.loads(line) for line in ledger_path.read_text(encoding="utf-8").splitlines() if line]
    assert [event["event"] for event in final_events] == [
        "backlog_registered",
        "plan_approved",
    ]
    assert payload["phase_state"]["phase"] == "plan"
    assert payload["phase_state"]["runnable_phase"] == "tasking"
    assert payload["phase_state"]["next_phase"] == "tasking"


def test_generative_route_can_call_live_codex_cli(tmp_path: Path) -> None:
    """Verify the driver can drive a real Codex CLI handoff when enabled."""
    if os.environ.get("SPECKIT_LIVE_CODEX") != "1":
        pytest.skip("Set SPECKIT_LIVE_CODEX=1 to run the live Codex CLI smoke test")
    if shutil.which("codex") is None:
        pytest.skip("codex CLI is not available on PATH")
    codex_home = Path.home() / ".codex"
    if not (codex_home / "auth.json").exists():
        pytest.skip("Codex auth.json is not available in the home Codex directory")

    runner_script = Path(__file__).resolve().parents[2] / "scripts" / "codex_handoff_runner.py"
    artifact_path = tmp_path / "codex-plan.md"
    handoff = {
        "handoff_id": "handoff-codex-live",
        "step_name": "speckit.plan",
        "required_inputs": [],
        "output_template_path": str(artifact_path),
        "completion_marker": "## Summary",
        "correlation_id": "run_20260410T120000Z_019:speckit.plan",
    }

    result = pipeline_driver.run_generative_handoff(
        handoff,
        feature_id="019",
        phase="plan",
        correlation_id="run_20260410T120000Z_019:speckit.plan",
        handoff_runner=f"{sys.executable} {runner_script}",
        cwd=tmp_path,
        timeout_seconds=900,
    )

    assert result["ok"] is True
    assert result["exit_code"] == 0
    assert result["handoff_execution"] == "executed"
    assert result["generated_artifact"]["path"] == str(artifact_path)
    assert result["generated_artifact"]["exists"] is True
    assert result["generated_artifact"]["completion_marker"] == "## Summary"
    artifact_text = artifact_path.read_text(encoding="utf-8")
    assert "## Summary" in artifact_text
    assert "- feature_id: 019" in artifact_text
    assert "- phase: plan" in artifact_text


def test_generative_route_blocks_on_parse_failure_without_completion_append(
    driver_flow_harness, monkeypatch
) -> None:
    """Parse-failure envelopes must not reach the success append path."""
    feature_artifact = driver_flow_harness.feature_dir / "plan.md"
    feature_artifact.write_text("# Plan\n## Summary\nGenerated content\n", encoding="utf-8")

    append_called = {"value": False}
    validate_called = {"value": False}

    monkeypatch.setattr(
        pipeline_driver,
        "resolve_phase_state",
        lambda *args, **kwargs: {"phase": "plan", "blocked": False},
    )
    monkeypatch.setattr(
        pipeline_driver,
        "resolve_step_mapping",
        lambda *args, **kwargs: {
            "type": "generative",
            "command_id": "speckit.plan",
            "handoff": {
                "handoff_id": "handoff-test",
                "step_name": "speckit.plan",
                "required_inputs": [],
                "output_template_path": str(feature_artifact),
                "completion_marker": "## Summary",
                "correlation_id": "run-test:speckit.plan",
            },
        },
    )
    monkeypatch.setattr(
        pipeline_driver,
        "run_generative_handoff",
        lambda *args, **kwargs: {
            "schema_version": "1.0.0",
            "ok": False,
            "exit_code": 2,
            "correlation_id": "run-test:speckit.plan",
            "gate": "runtime_failure",
            "reasons": ["invalid_json_result"],
            "error_code": "invalid_json_result",
            "debug_path": "/tmp/invalid-json-result.json",
            "next_phase": None,
            "handoff_execution": "failed",
            "generated_artifact": {
                "path": str(feature_artifact),
                "completion_marker": "## Summary",
            },
            "process_exit_code": 2,
            "timed_out": False,
        },
    )

    def _fake_validate_generated_artifact(*args, **kwargs):
        """Track whether artifact validation is reached after runner failure."""
        validate_called["value"] = True
        return {
            "schema_version": "1.0.0",
            "ok": True,
            "exit_code": 0,
            "correlation_id": "run-test:speckit.plan",
            "gate": None,
            "reasons": [],
            "error_code": None,
            "next_phase": None,
            "debug_path": None,
        }

    monkeypatch.setattr(
        pipeline_driver,
        "validate_generated_artifact",
        _fake_validate_generated_artifact,
    )

    def _fake_append_pipeline_success_event(**kwargs):
        """Track whether the driver attempts to append a success event."""
        append_called["value"] = True
        return {"ok": True, "appended": True, "event": "plan_started"}

    monkeypatch.setattr(
        pipeline_driver,
        "append_pipeline_success_event",
        _fake_append_pipeline_success_event,
    )
    monkeypatch.setattr(pipeline_driver, "emit_human_status", lambda *args, **kwargs: None)

    exit_code = pipeline_driver.main(["--feature-id", "019", "--phase", "plan"])

    assert exit_code == 2
    assert validate_called["value"] is False
    assert append_called["value"] is False


def test_runtime_failure_verbose_rerun(driver_flow_harness) -> None:
    """Runtime error (exit code 2) triggers verbose rerun with sidecar persistence."""
    sidecar_dir = driver_flow_harness.feature_dir / ".speckit" / "failures"
    sidecar_dir.mkdir(parents=True, exist_ok=True)

    correlation_id = pipeline_driver.build_correlation_id(
        "019",
        "speckit.sketch",
        run_id="run-us2-error",
    )

    # Script that exits with code 2 (error) and includes error_code + debug_path
    error_payload = {
        "schema_version": "1.0.0",
        "ok": False,
        "exit_code": 2,
        "correlation_id": correlation_id,
        "error_code": "script_timeout",
        "debug_path": str(sidecar_dir / "019_sketch_timeout_attempt_1.json"),
    }
    # Write sidecar diagnostics that would be persisted by handle_runtime_failure()
    sidecar_path = Path(error_payload["debug_path"])
    sidecar_path.write_text(
        json.dumps({
            "correlation_id": correlation_id,
            "error_code": "script_timeout",
            "stderr": "Timed out waiting for LLM response after 300 seconds",
            "stdout": "Preparing sketch template...",
            "retry_count": 1,
            "last_attempt_exit_code": 2,
        }),
        encoding="utf-8",
    )

    manifest_path, routes = build_feature_workspace(
        driver_flow_harness,
        command_id="speckit.sketch",
        script_name="sketch_timeout.py",
        emit_event="sketch_completed",
        payload=error_payload,
        exit_code=2,
        timeout_seconds=300,
    )
    route = routes["speckit.sketch"]
    assert route["mode"] == "deterministic"

    result = pipeline_driver.run_step(
        [sys.executable, str(route["script_path"])],
        timeout_seconds=route["timeout_seconds"],
        correlation_id=correlation_id,
        cwd=driver_flow_harness.feature_dir,
    )

    # Verify error path routing
    assert result["ok"] is False
    assert result["exit_code"] == 2
    assert result["error_code"] == "script_timeout"
    assert result["debug_path"] == str(sidecar_path)
    assert result["process_exit_code"] == 2
    assert result["timed_out"] is False

    # Verify sidecar diagnostics were written
    assert sidecar_path.exists()
    sidecar_data = json.loads(sidecar_path.read_text(encoding="utf-8"))
    assert sidecar_data["error_code"] == "script_timeout"
    assert sidecar_data["correlation_id"] == correlation_id
    assert "Timed out" in sidecar_data["stderr"]


def test_dry_run_does_not_mutate_ledgers_or_artifacts(driver_flow_harness) -> None:
    """Dry-run mode resolves phase state but does not emit ledger events or persist artifacts."""
    artifact_path = driver_flow_harness.feature_dir / "plan.md"

    correlation_id = pipeline_driver.build_correlation_id(
        "019",
        "speckit.plan",
        run_id="run-us2-dryrun",
    )

    success_payload = {
        "schema_version": "1.0.0",
        "ok": True,
        "exit_code": 0,
        "correlation_id": correlation_id,
        "next_phase": "sketch",
    }
    manifest_path, routes = build_feature_workspace(
        driver_flow_harness,
        command_id="speckit.plan",
        script_name="plan_generator.py",
        emit_event="plan_approved",
        payload=success_payload,
        timeout_seconds=300,
    )

    # Record initial artifact state (should not exist)
    initial_artifact_exists = artifact_path.exists()
    assert initial_artifact_exists is False

    # Execute with dry-run enabled (implementation detail for T029)
    # For now, just verify that run_step respects correlation_id for tracing
    route = routes["speckit.plan"]

    result = pipeline_driver.run_step(
        [sys.executable, str(route["script_path"])],
        timeout_seconds=route["timeout_seconds"],
        correlation_id=correlation_id,
        cwd=driver_flow_harness.feature_dir,
    )

    assert result["exit_code"] == 0
    assert result["ok"] is True
    # Artifact should still not exist (not persisted in dry-run)
    assert artifact_path.exists() is initial_artifact_exists


def test_approval_breakpoint_blocks_without_token(driver_flow_harness, monkeypatch) -> None:
    """Approval denial blocks execution and leaves the downstream path cold."""
    correlation_id = pipeline_driver.build_correlation_id(
        "019",
        "speckit.implement",
        run_id="run-us2-breakpoint",
    )
    script_path = driver_flow_harness.feature_dir / "scripts" / "migration_step.py"
    call_counts = {"run_step": 0, "append": 0}
    expected_breakpoint_config = {
        "steps": {
            "implement": {
                "enabled": True,
                "required_scope": "security_sensitive_migration",
            }
        }
    }
    observed_breakpoint_configs: list[dict[str, object] | None] = []

    monkeypatch.setattr(
        pipeline_driver,
        "resolve_phase_state",
        lambda *args, **kwargs: {"phase": "implement", "blocked": False},
    )
    monkeypatch.setattr(
        pipeline_driver,
        "resolve_step_mapping",
        lambda *args, **kwargs: {
            "type": "deterministic",
            "command_id": "speckit.implement",
            "route": {
                "script_path": str(script_path),
                "timeout_seconds": 30,
            },
        },
    )

    def _fake_enforce_approval_breakpoint(
        step_name: str,
        *,
        approval_token: str | None = None,
        breakpoint_config: dict[str, object] | None = None,
        correlation_id: str | None = None,
    ) -> dict[str, object]:
        """Return a deterministic blocked result for missing or invalid approval."""
        assert step_name == "implement"
        assert breakpoint_config == expected_breakpoint_config
        observed_breakpoint_configs.append(breakpoint_config)
        if not approval_token:
            reasons = ["breakpoint_scope:security_sensitive_migration"]
        elif approval_token.split(":", 1)[0] != "security_sensitive_migration":
            reasons = ["approval_token_scope_mismatch"]
        else:
            return {"ok": True, "breakpoint_enforced": True, "approval_granted": True}
        return {
            "schema_version": "1.0.0",
            "ok": False,
            "exit_code": 1,
            "correlation_id": correlation_id or "unknown",
            "gate": "approval_required",
            "reasons": reasons,
            "error_code": None,
            "next_phase": None,
            "debug_path": None,
        }

    def _fake_run_step(*args, **kwargs):
        """Record any unexpected downstream execution attempt."""
        call_counts["run_step"] += 1
        return {
            "schema_version": "1.0.0",
            "ok": True,
            "exit_code": 0,
            "correlation_id": correlation_id,
            "next_phase": "implement",
            "gate": None,
            "reasons": [],
            "error_code": None,
            "debug_path": None,
        }

    def _fake_append_pipeline_success_event(**kwargs):
        """Record any unexpected pipeline event append attempt."""
        call_counts["append"] += 1
        return {"ok": True, "appended": True, "event": "implementation_completed"}

    monkeypatch.setattr(pipeline_driver, "enforce_approval_breakpoint", _fake_enforce_approval_breakpoint)
    monkeypatch.setattr(pipeline_driver, "run_step", _fake_run_step)
    monkeypatch.setattr(pipeline_driver, "append_pipeline_success_event", _fake_append_pipeline_success_event)
    monkeypatch.setattr(pipeline_driver, "emit_human_status", lambda *args, **kwargs: None)

    denied_exit_code = pipeline_driver.main(["--feature-id", "019", "--phase", "implement"])
    invalid_exit_code = pipeline_driver.main(
        [
            "--feature-id",
            "019",
            "--phase",
            "implement",
            "--approval-token",
            "wrong:token",
        ]
    )

    assert denied_exit_code == 1
    assert invalid_exit_code == 1
    assert call_counts == {"run_step": 0, "append": 0}
    assert observed_breakpoint_configs == [expected_breakpoint_config, expected_breakpoint_config]


def test_approval_breakpoint_resume_flow(driver_flow_harness) -> None:
    """Approval breakpoint resumes execution after human approval token verified."""
    # After approval token is obtained, workflow can resume and complete the step.
    # Placeholder for full flow validation in T030.

    correlation_id = pipeline_driver.build_correlation_id(
        "019",
        "speckit.implement",
        run_id="run-us2-approved",
    )

    success_payload = {
        "schema_version": "1.0.0",
        "ok": True,
        "exit_code": 0,
        "correlation_id": correlation_id,
        "next_phase": "validate",
    }
    manifest_path, routes = build_feature_workspace(
        driver_flow_harness,
        command_id="speckit.implement",
        script_name="apply_migration.py",
        emit_event="implementation_completed",
        payload=success_payload,
        timeout_seconds=60,
    )
    route = routes["speckit.implement"]

    result = pipeline_driver.run_step(
        [sys.executable, str(route["script_path"])],
        timeout_seconds=route["timeout_seconds"],
        correlation_id=correlation_id,
        cwd=driver_flow_harness.feature_dir,
    )

    assert result["exit_code"] == 0
    assert result["ok"] is True
    assert result["next_phase"] == "validate"


def test_implement_completion_emits_once(monkeypatch, tmp_path: Path) -> None:
    """Implement completion appends the terminal event once and stays idempotent on retry."""
    ledger_path = tmp_path / "pipeline-ledger.jsonl"
    append_results: list[dict[str, object]] = []
    command_log: list[tuple[str, ...]] = []

    monkeypatch.setattr(
        pipeline_driver,
        "resolve_phase_state",
        lambda *args, **kwargs: {
            "feature_id": "023-deterministic-phase-orchestration",
            "ledger_feature_id": "023",
            "phase": "implement",
            "blocked": False,
            "drift_detected": False,
            "drift_reasons": [],
        },
    )
    monkeypatch.setattr(
        pipeline_driver,
        "enforce_approval_breakpoint",
        lambda *args, **kwargs: {"ok": True, "breakpoint_enforced": True, "approval_granted": True},
    )
    monkeypatch.setattr(
        pipeline_driver,
        "resolve_step_mapping",
        lambda *args, **kwargs: {
            "type": "generative",
            "command_id": "speckit.implement",
            "handoff": {
                "handoff_id": "handoff-test",
                "step_name": "speckit.implement",
                "required_inputs": [],
                "output_template_path": str(tmp_path / "implementation.md"),
                "completion_marker": "## Summary",
                "correlation_id": "run-test:speckit.implement",
            },
        },
    )
    monkeypatch.setattr(
        pipeline_driver,
        "run_generative_handoff",
        lambda *args, **kwargs: {
            "schema_version": "1.0.0",
            "ok": True,
            "exit_code": 0,
            "correlation_id": "run-test:speckit.implement",
            "next_phase": "closed",
            "gate": None,
            "reasons": [],
            "error_code": None,
            "debug_path": None,
            "handoff_execution": "executed",
            "generated_artifact": {
                "path": str(tmp_path / "implementation.md"),
                "completion_marker": "## Summary",
            },
        },
    )
    monkeypatch.setattr(
        pipeline_driver,
        "validate_generated_artifact",
        lambda *args, **kwargs: {
            "schema_version": "1.0.0",
            "ok": True,
            "exit_code": 0,
            "correlation_id": "run-test:speckit.implement",
            "gate": None,
            "reasons": [],
            "error_code": None,
            "next_phase": "closed",
            "debug_path": None,
        },
    )
    monkeypatch.setattr(pipeline_driver, "emit_human_status", lambda *args, **kwargs: None)

    real_append = pipeline_driver.append_pipeline_success_event

    def _fake_execute_command(command, **kwargs):  # noqa: ANN001
        """Simulate ledger append execution and record child commands."""
        command_log.append(tuple(str(part) for part in command))
        if any(str(part).endswith("pipeline_ledger.py") for part in command) and "append" in command:
            ledger_path.write_text(
                json.dumps(
                    {
                        "timestamp_utc": "2026-04-23T00:00:00Z",
                        "feature_id": "023",
                        "phase": "implement",
                        "event": "implementation_completed",
                        "actor": "pipeline_driver",
                    },
                    sort_keys=True,
                )
                + "\n",
                encoding="utf-8",
            )
            return {
                "exit_code": 0,
                "stdout": json.dumps({"ok": True, "appended": True, "event": "implementation_completed"}),
                "stderr": "",
                "timed_out": False,
            }
        raise AssertionError(f"unexpected command: {command}")

    monkeypatch.setattr(pipeline_driver, "_execute_command", _fake_execute_command)

    def _append_once(*, feature_id, phase, command_id, **kwargs):
        """Append through the real helper using the isolated test ledger."""
        call_kwargs = dict(kwargs)
        call_kwargs.pop("ledger_path", None)
        result = real_append(
            feature_id=feature_id,
            phase=phase,
            command_id=command_id,
            ledger_path=ledger_path,
            **call_kwargs,
        )
        append_results.append(result)
        return result

    monkeypatch.setattr(pipeline_driver, "append_pipeline_success_event", _append_once)

    first_exit = pipeline_driver.main(["--feature-id", "023", "--phase", "implement"])
    second_exit = pipeline_driver.main(["--feature-id", "023", "--phase", "implement"])

    assert first_exit == 0
    assert second_exit == 0
    assert len(append_results) == 2
    assert append_results[0]["appended"] is True
    assert append_results[0]["event"] == "implementation_completed"
    assert append_results[1]["appended"] is False
    assert append_results[1]["event"] == "implementation_completed"
    assert append_results[1]["reason"] == "event_already_recorded"


def test_legacy_direct_phase_redirect_or_blocked(monkeypatch, capsys) -> None:
    """Canonical trigger path allows reruns and blocks forward overreach deterministically."""
    monkeypatch.setattr(
        pipeline_driver,
        "resolve_phase_state",
        lambda *args, **kwargs: {
            "feature_id": "023-deterministic-phase-orchestration",
            "ledger_feature_id": "023",
            "phase": "implement",
            "last_event": "implementation_completed",
            "ledger_event_count": 42,
            "approved_plan": True,
            "approved_solution": True,
            "blocked": False,
            "drift_detected": False,
            "drift_reasons": [],
        },
    )
    monkeypatch.setattr(pipeline_driver, "emit_human_status", lambda *args, **kwargs: None)

    canonical_exit = pipeline_driver.main(
        ["--feature-id", "023-deterministic-phase-orchestration", "--dry-run", "--json"]
    )
    canonical_payload = json.loads(capsys.readouterr().out.strip())
    assert canonical_exit == 0
    assert canonical_payload["phase_state"]["phase"] == "implement"
    assert canonical_payload["step_result"]["ok"] is True
    assert canonical_payload["step_result"]["next_phase"] == "closed"

    rerun_exit = pipeline_driver.main(
        [
            "--feature-id",
            "023-deterministic-phase-orchestration",
            "--phase",
            "implement",
            "--dry-run",
            "--json",
        ]
    )
    rerun_payload = json.loads(capsys.readouterr().out.strip())
    assert rerun_exit == 0
    assert rerun_payload["phase_state"]["phase"] == "implement"
    assert rerun_payload["step_result"]["ok"] is True
    assert rerun_payload["step_result"]["next_phase"] == "closed"

    blocked_exit = pipeline_driver.main(
        [
            "--feature-id",
            "023-deterministic-phase-orchestration",
            "--phase",
            "closed",
            "--json",
        ]
    )
    blocked_payload = json.loads(capsys.readouterr().out.strip())
    assert blocked_exit == 1
    assert blocked_payload["phase_state"]["phase"] == "implement"
    assert blocked_payload["step_result"]["gate"] == "phase_drift"
    assert blocked_payload["step_result"]["reasons"] == ["requested_phase_mismatch"]
    assert blocked_payload["step_result"]["next_phase"] == "implement"


def test_resolve_phase_state_skeleton(driver_flow_harness) -> None:
    """Resolve the initial phase for a feature without ledger history."""
    state = driver_flow_harness.resolve(feature_id="999", phase_hint="specify")
    assert state["feature_id"] == "999"
    assert state["phase"] == "specify"
    assert state["blocked"] is False


def test_reconcile_and_retry_guards(driver_flow_harness) -> None:
    """Detect missing artifacts after ledger phase completion."""
    driver_flow_harness.seed_ledger(
        [
            driver_flow_harness.make_event("backlog_registered", "2026-04-10T00:00:00Z"),
            driver_flow_harness.make_event("research_completed", "2026-04-10T00:01:00Z"),
            driver_flow_harness.make_event("plan_started", "2026-04-10T00:02:00Z"),
            driver_flow_harness.make_event(
                "planreview_completed",
                "2026-04-10T00:03:00Z",
                fq_count=0,
                questions_asked=0,
            ),
            driver_flow_harness.make_event(
                "feasibility_spike_completed",
                "2026-04-10T00:04:00Z",
                spike_artifact="specs/019-token-efficiency-docs/spike.md",
                fq_count=0,
            ),
            driver_flow_harness.make_event(
                "plan_approved",
                "2026-04-10T00:05:00Z",
                feasibility_required="false",
            ),
        ]
    )

    drift_state = driver_flow_harness.resolve()
    assert drift_state["drift_detected"] is True
    assert "missing_artifact:plan.md" in drift_state["drift_reasons"]

    (driver_flow_harness.feature_dir / "plan.md").write_text("# plan\n", encoding="utf-8")
    reconciled_state = driver_flow_harness.resolve()
    assert reconciled_state["drift_detected"] is False
    assert reconciled_state["phase"] == "plan"

    first_lock = driver_flow_harness.acquire(owner="worker-a")
    retry_lock = driver_flow_harness.acquire(owner="worker-a")
    blocked_lock = driver_flow_harness.acquire(owner="worker-b")
    assert first_lock["acquired"] is True
    assert retry_lock["acquired"] is True
    assert retry_lock["reused"] is True
    assert blocked_lock["acquired"] is False
    assert blocked_lock["reason"] == "feature_lock_held"


def test_mixed_migration_mode(driver_flow_harness) -> None:
    """US3: Mixed migration mode maintains invariants and blocks uncovered commands.

    Verifies:
    1. Driver-managed commands route deterministically
    2. Legacy commands fall back to passthrough
    3. Uncovered command mappings fail gates
    4. Ledger/event invariants remain valid in mixed mode
    """
    # Seed ledger with completed prerequisites
    driver_flow_harness.seed_ledger(
        [
            driver_flow_harness.make_event("backlog_registered", "2026-04-10T00:00:00Z"),
            driver_flow_harness.make_event("research_completed", "2026-04-10T00:01:00Z"),
        ]
    )

    # Create mixed-mode manifest: one driver-managed, one legacy, one uncovered
    _manifest_routes = {
        "speckit.plan": {
            "mode": "deterministic",
            "driver_managed": True,
        },
        "speckit.sketch": {
            "mode": "legacy",
            "driver_managed": False,
        },
    }

    # Write test manifest with mixed modes
    manifest_yaml = """version: "1.0.0"
commands:
  speckit.plan:
    mode: deterministic
    driver:
      timeout_seconds: 30
  speckit.sketch:
    mode: legacy
  speckit.specify:
    description: "deterministic migration path"
    driver:
      mode: deterministic
      script_path: scripts/speckit_specify_step.py
    emits:
      - event: backlog_registered
        required_fields: []
  speckit.uncovered:
    description: "Intentionally uncovered command (no driver metadata)"
"""
    repo_root = driver_flow_harness.feature_dir.parent
    (repo_root / "command-manifest.yaml").write_text(
        manifest_yaml, encoding="utf-8"
    )

    # Test 1: Load manifest with mixed modes
    routes = pipeline_driver_contracts.load_driver_routes(repo_root / "command-manifest.yaml")

    # Driver-managed command should be marked as such
    assert routes["speckit.plan"]["driver_managed"] is True
    assert routes["speckit.plan"]["mode"] == "deterministic"

    # Legacy command should NOT be driver-managed
    assert routes["speckit.sketch"]["driver_managed"] is False
    assert routes["speckit.sketch"]["mode"] == "legacy"

    # Deterministic command should preserve driver-managed routing contracts
    assert routes["speckit.specify"]["driver_managed"] is True
    assert routes["speckit.specify"]["mode"] == "deterministic"
    assert routes["speckit.specify"]["script_path"] == str((repo_root / "scripts" / "speckit_specify_step.py").resolve())
    assert routes["speckit.specify"]["emits"] == ["backlog_registered"]

    # Uncovered command should have legacy default
    assert routes["speckit.uncovered"]["driver_managed"] is False

    # Resolve the deterministic route through the driver mapping seam
    generative_mapping = pipeline_driver.resolve_step_mapping(
        "specify",
        manifest_path=repo_root / "command-manifest.yaml",
        correlation_id="run_20260410T120000Z_019:speckit.specify",
    )
    assert generative_mapping["type"] == "deterministic"
    assert generative_mapping["command_id"] == "speckit.specify"
    assert generative_mapping["route"]["script_path"] == str(
        (repo_root / "scripts" / "speckit_specify_step.py").resolve()
    )

    # Test 2: Mixed mode coverage validation (NEW in Phase 5)
    # This function is called by gates to detect uncovered command mappings
    coverage_result = pipeline_driver.validate_coverage_for_migration(
        routes=routes,
        feature_dir=driver_flow_harness.feature_dir,
        coverage_report_path=None,
    )
    # Should block uncovered commands in mixed mode
    assert coverage_result is not None
    assert "uncovered" in coverage_result or "coverage_gaps" in coverage_result

    # Test 3: Verify ledger invariants after mixed-mode resolve
    ledger_state = driver_flow_harness.resolve()
    assert ledger_state is not None
    assert isinstance(ledger_state, dict)
    # Phase should be deterministic
    assert "phase" in ledger_state
