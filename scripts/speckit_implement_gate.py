#!/usr/bin/env python3
"""Deterministic task gate checks for /speckit.implement execution."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Sequence

import task_ledger
from speckit_implement_contract import compute_payload_digest

TASK_LINE_RE = re.compile(r"^\s*-\s*\[(?P<state>[ xX])\]\s+(?P<task_id>T\d{3})\b")
CHECKBOX_RE = re.compile(r"^\s*-\s*\[(?P<state>[ xX])\]")
PHASE_HEADER_RE = re.compile(r"^\s*##\s+(?P<title>.+?)\s*$")
PIPELINE_FEATURE_SUMMARY_RE = re.compile(
    r"feature\s+(?P<feature_id>\d+):\s+closed=(?P<closed>\d+)\s+open=(?P<open>\d+)\s+active=(?P<active>\S+)"
)
IMPLEMENTATION_COMPLETED_EVENT = "implementation_completed"
IMPLEMENTATION_PHASE_NAME = "implement"


def _nonempty_string(value: Any) -> bool:
    """Check whether a value contains non-whitespace text."""
    return isinstance(value, str) and value.strip() != ""


def _string_list(value: Any, allow_empty: bool = False) -> bool:
    """Check the shape of a list of strings."""
    if not isinstance(value, list):
        return False
    if not allow_empty and len(value) == 0:
        return False
    return all(_nonempty_string(item) for item in value)


def _json_print(payload: dict[str, Any], as_json: bool) -> None:
    """Write a JSON payload for the CLI caller."""
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True))
        return
    status = "ok" if payload.get("ok") else "blocked"
    print(f"status={status}")
    reasons = payload.get("reasons", [])
    if reasons:
        print("reasons=" + ",".join(str(reason) for reason in reasons))


def _exit_payload(ok: bool, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Emit a gate result and return its exit status."""
    payload["ok"] = ok
    return (0 if ok else 2, payload)


def _find_task_in_text(tasks_content: str, task_id: str) -> bool:
    """Find a task entry in the supplied text."""
    pattern = re.compile(rf"^\s*-\s*\[[ xX]\]\s+{re.escape(task_id)}\b")
    for line in tasks_content.splitlines():
        if pattern.match(line):
            return True
    return False


def _find_task_in_tasks_file(tasks_file: Path, task_id: str) -> bool:
    """Find a task entry in a tasks file."""
    return _find_task_in_text(tasks_file.read_text(encoding="utf-8"), task_id)


def _extract_task_ids(lines: list[str]) -> list[str]:
    """Return ordered task IDs from a phase window."""
    task_ids: list[str] = []
    for line in lines:
        match = TASK_LINE_RE.match(line)
        if match:
            task_ids.append(match.group("task_id"))
    return task_ids


def _ordered_task_ids_from_tasks_file(tasks_file: Path) -> list[str]:
    """Return ordered task IDs from the current feature tasks file."""
    if not tasks_file.exists():
        return []
    return _extract_task_ids(tasks_file.read_text(encoding="utf-8").splitlines())


def _task_exists_on_main(tasks_file: Path, task_id: str) -> bool | None:
    """Return task presence from main branch tasks file, or None if unavailable."""
    repo_root = Path(__file__).resolve().parent.parent
    try:
        relative_tasks = tasks_file.resolve().relative_to(repo_root)
    except ValueError:
        return None

    result = subprocess.run(
        ["git", "show", f"main:{relative_tasks.as_posix()}"],
        cwd=repo_root,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return _find_task_in_text(result.stdout, task_id)


def _task_preflight(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Validate that implement-time artifacts exist before task execution begins."""
    feature_dir = Path(args.feature_dir).resolve()
    tasks_file = Path(args.tasks_file).resolve() if args.tasks_file else feature_dir / "tasks.md"
    reasons: list[str] = []
    task_present_in_tasks_file: bool | None = None
    task_present_in_main: bool | None = None

    if not feature_dir.exists():
        reasons.append("missing_feature_dir")
    if not tasks_file.exists():
        reasons.append("missing_tasks_md")
    if tasks_file.exists():
        task_present_in_tasks_file = _find_task_in_tasks_file(tasks_file, args.task_id)
        if not task_present_in_tasks_file:
            task_present_in_main = _task_exists_on_main(tasks_file, args.task_id)
            if task_present_in_main:
                reasons.append("feature_branch_stale")
            else:
                reasons.append("task_not_found_in_tasks_md")

    payload: dict[str, Any] = {
        "mode": "task_preflight",
        "feature_dir": str(feature_dir),
        "task_id": args.task_id,
        "tasks_file": str(tasks_file),
        "task_present_in_tasks_file": task_present_in_tasks_file,
        "task_present_in_main": task_present_in_main,
        "reasons": reasons,
    }
    return _exit_payload(len(reasons) == 0, payload)


def _validate_test_runs(data: dict[str, Any], reasons: list[str], warnings: list[str]) -> None:
    """Validate task evidence describing test runs."""
    test_runs = data.get("test_runs")
    legacy_test_commands = data.get("test_commands")

    if test_runs is None:
        if legacy_test_commands is None:
            reasons.append("missing_test_runs")
            return
        if not _string_list(legacy_test_commands, allow_empty=False):
            reasons.append("invalid_legacy_test_commands")
            return
        warnings.append("legacy_test_commands_used")
        return

    if not isinstance(test_runs, list) or len(test_runs) == 0:
        reasons.append("invalid_test_runs")
        return

    for idx, run in enumerate(test_runs):
        if not isinstance(run, dict):
            reasons.append(f"invalid_test_runs_item_{idx}")
            continue
        if not _nonempty_string(run.get("command")):
            reasons.append(f"invalid_test_runs_command_{idx}")
        if not isinstance(run.get("exit_code"), int):
            reasons.append(f"invalid_test_runs_exit_code_{idx}")
        if "output" in run and not isinstance(run.get("output"), str):
            reasons.append(f"invalid_test_runs_output_{idx}")


def _offline_qa_payload(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Load the persisted offline QA evidence."""
    payload_path = Path(args.payload_file).resolve()
    reasons: list[str] = []
    warnings: list[str] = []

    if not payload_path.exists():
        return _exit_payload(
            False,
            {
                "mode": "validate_offline_qa_payload",
                "payload_file": str(payload_path),
                "reasons": ["missing_payload_file"],
                "warnings": [],
            },
        )

    try:
        data = json.loads(payload_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _exit_payload(
            False,
            {
                "mode": "validate_offline_qa_payload",
                "payload_file": str(payload_path),
                "reasons": ["invalid_payload_json"],
                "warnings": [],
            },
        )

    for field in ("feature_id", "task_id", "diff", "payload_run_id", "payload_digest"):
        if not _nonempty_string(data.get(field)):
            reasons.append(f"invalid_{field}")
    if _nonempty_string(data.get("payload_digest")):
        if compute_payload_digest(data) != data.get("payload_digest"):
            reasons.append("invalid_payload_digest")

    if not _string_list(data.get("acceptance_criteria"), allow_empty=False):
        reasons.append("invalid_acceptance_criteria")
    if not _string_list(data.get("quality_guards"), allow_empty=False):
        reasons.append("invalid_quality_guards")
    if not _string_list(data.get("changed_files"), allow_empty=False):
        reasons.append("invalid_changed_files")
    if "known_risks" in data and not _string_list(data.get("known_risks"), allow_empty=True):
        reasons.append("invalid_known_risks")

    _validate_test_runs(data, reasons, warnings)

    payload: dict[str, Any] = {
        "mode": "validate_offline_qa_payload",
        "payload_file": str(payload_path),
        "reasons": reasons,
        "warnings": warnings,
    }
    return _exit_payload(len(reasons) == 0, payload)


def _validate_task_evidence(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Check whether the task has the evidence required for closeout."""
    reasons: list[str] = []
    task_kind = args.task_kind

    tests_passed = args.tests_passed == "pass"
    smoke_exit = args.smoke_exit
    live_check_exit = args.live_check_exit

    if not tests_passed:
        reasons.append("tests_not_passing")

    if task_kind == "module":
        if smoke_exit is None:
            reasons.append("missing_smoke_exit")
        elif smoke_exit != 0:
            reasons.append("smoke_check_failed")

    if task_kind == "integration":
        if live_check_exit is None:
            reasons.append("missing_live_check_exit")
        elif live_check_exit != 0:
            reasons.append("live_check_failed")

    for guard_name in (
        "state_safety",
        "transaction_integrity",
        "async_safety",
        "observability",
    ):
        value = getattr(args, guard_name)
        if value == "fail":
            reasons.append(f"{guard_name}_failed")

    payload: dict[str, Any] = {
        "mode": "validate_task_evidence",
        "task_kind": task_kind,
        "tests_passed": tests_passed,
        "smoke_exit": smoke_exit,
        "live_check_exit": live_check_exit,
        "state_safety": args.state_safety,
        "transaction_integrity": args.transaction_integrity,
        "async_safety": args.async_safety,
        "observability": args.observability,
        "reasons": reasons,
    }
    return _exit_payload(len(reasons) == 0, payload)


def _find_phase_window(tasks_file: Path, phase_name: str) -> tuple[int, int] | None:
    """Locate the phase containing the requested task."""
    lines = tasks_file.read_text(encoding="utf-8").splitlines()
    start_idx: int | None = None
    normalized_target = phase_name.strip().lower()

    for idx, line in enumerate(lines):
        match = PHASE_HEADER_RE.match(line)
        if not match:
            continue
        title = match.group("title").strip()
        if title.lower() == normalized_target:
            start_idx = idx
            break
    if start_idx is None:
        return None

    end_idx = len(lines)
    for idx in range(start_idx + 1, len(lines)):
        if PHASE_HEADER_RE.match(lines[idx]):
            end_idx = idx
            break
    return (start_idx, end_idx)


def _find_phase_window_for_task_id(tasks_file: Path, task_id: str) -> tuple[int, int] | None:
    """Locate the phase window that contains a specific task ID."""
    lines = tasks_file.read_text(encoding="utf-8").splitlines()
    task_line_idx: int | None = None
    for idx, line in enumerate(lines):
        match = TASK_LINE_RE.match(line)
        if match and match.group("task_id") == task_id:
            task_line_idx = idx
            break
    if task_line_idx is None:
        return None

    start_idx: int | None = None
    for idx in range(task_line_idx, -1, -1):
        if PHASE_HEADER_RE.match(lines[idx]):
            start_idx = idx
            break
    if start_idx is None:
        return None

    end_idx = len(lines)
    for idx in range(start_idx + 1, len(lines)):
        if PHASE_HEADER_RE.match(lines[idx]):
            end_idx = idx
            break
    return (start_idx, end_idx)


def _count_open_tasks(lines: list[str]) -> list[str]:
    """Count task entries that remain unchecked."""
    open_task_ids: list[str] = []
    for line in lines:
        match = TASK_LINE_RE.match(line)
        if not match:
            continue
        if match.group("state").strip() == "":
            open_task_ids.append(match.group("task_id"))
    return open_task_ids


def _find_matching_e2e_scripts(repo_root: Path, feature_dir: Path) -> list[str]:
    """Find feature-specific end-to-end test scripts."""
    scripts_dir = repo_root / "scripts"
    feature_name = feature_dir.name
    normalized = feature_name.replace("-", "_")

    exact = scripts_dir / f"e2e_{normalized}.sh"
    if exact.exists():
        return [str(exact)]

    feature_id = feature_name.split("-", 1)[0]
    if feature_id.isdigit():
        matches = sorted(scripts_dir.glob(f"e2e_{feature_id}_*.sh"))
    else:
        matches = sorted(scripts_dir.glob(f"e2e_*{normalized}*.sh"))
    return [str(path) for path in matches]


def _task_ledger_phase_state(
    repo_root: Path,
    feature_id: str,
    phase_task_ids: list[str],
) -> dict[str, Any]:
    """Derive phase task status from the task ledger."""
    ledger_path = repo_root / ".speckit" / "task-ledger.jsonl"
    events = task_ledger.read_events(ledger_path)
    errors, feature_states = task_ledger.validate_sequence(events)
    feature_state = feature_states.get(feature_id, task_ledger.FeatureState())

    registered_task_ids: list[str] = []
    open_registered_task_ids: list[str] = []
    closed_task_ids: list[str] = []
    unregistered_task_ids: list[str] = []
    for task_id in phase_task_ids:
        task_state = feature_state.tasks.get(task_id)
        if task_state is None or not task_state.registered:
            unregistered_task_ids.append(task_id)
            continue
        registered_task_ids.append(task_id)
        if task_state.closed:
            closed_task_ids.append(task_id)
        else:
            open_registered_task_ids.append(task_id)

    return {
        "valid": not errors,
        "errors": errors,
        "phase_task_ids": phase_task_ids,
        "registered_task_ids": registered_task_ids,
        "open_registered_task_ids": open_registered_task_ids,
        "closed_task_ids": closed_task_ids,
        "unregistered_task_ids": unregistered_task_ids,
        "continuation_task_id": open_registered_task_ids[0] if open_registered_task_ids else None,
        "feature_state": feature_state,
    }


def _run_story_acceptance(
    repo_root: Path, feature_dir: Path, *, story_id: int | None = None,
) -> dict[str, Any]:
    """Require passing pytest cases from one story or the complete acceptance suite."""
    tasks_file = feature_dir / "tasks.md"
    if not tasks_file.is_file():
        return {"ok": False, "missing_files": [str(tasks_file)]}

    story_ids: set[int] = set()
    for name in ("spec.md", "tasks.md") if story_id is None else ():
        document = feature_dir / name
        if not document.is_file():
            continue
        for line in document.read_text(encoding="utf-8").splitlines():
            heading = re.match(r"^#{2,3}\s+(?:Phase \d+:\s+)?User Story (\d+)\b", line, re.I)
            if heading:
                story_ids.add(int(heading[1]))
            if name == "tasks.md" and TASK_LINE_RE.match(line):
                story_ids.update(int(tag) for tag in re.findall(r"\[US(\d+)\]", line))

    acceptance_dir = feature_dir / ".speckit" / "acceptance-tests"
    if story_id is None:
        suites = sorted({acceptance_dir / f"story-{number}.py" for number in story_ids}
                        | set(acceptance_dir.glob("story-*.py")))
    else:
        suites = [acceptance_dir / f"story-{story_id}.py"]
    missing = [str(path) for path in suites if not path.is_file()]
    if missing or not suites:
        return {"ok": not missing, "missing_files": missing, "suites": len(suites)}

    with tempfile.TemporaryDirectory(prefix="speckit-acceptance-") as tmp:
        report = Path(tmp) / "pytest.xml"
        run = subprocess.run(
            [sys.executable, str(repo_root / "scripts" / "pytest_guard.py"), "run", "--",
             f"--rootdir={repo_root}", f"--junitxml={report}", "-o", "junit_family=xunit1",
             *(str(path) for path in suites)],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        passed: set[Path] = set()
        skipped = False
        if report.is_file():
            for case in ET.parse(report).iter("testcase"):
                filename = case.get("file")
                if case.find("skipped") is not None:
                    skipped = True
                elif filename and case.find("failure") is None and case.find("error") is None:
                    passed.add((repo_root / filename).resolve())
        incomplete = [str(path) for path in suites if path.resolve() not in passed]
        return {"ok": run.returncode == 0 and not skipped and not incomplete,
                "incomplete_suites": incomplete, "suites": len(suites),
                "suite_paths": [str(path) for path in suites],
                "pytest_summary": (run.stdout or run.stderr).strip(), "skipped": skipped}


def _emit_implementation_completed_once(
    repo_root: Path,
    *,
    feature_dir: Path,
    feature_id: str,
    actor: str,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Append implementation_completed only after final story acceptance passes."""
    ledger_path = repo_root / ".speckit" / "pipeline-ledger.jsonl"
    assert_result = subprocess.run(
        [
            sys.executable,
            str(repo_root / "scripts" / "pipeline_ledger.py"),
            "assert-phase-complete",
            "--file",
            str(ledger_path),
            "--feature-id",
            feature_id,
            "--event",
            IMPLEMENTATION_COMPLETED_EVENT,
        ],
        capture_output=True,
        text=True,
    )
    if assert_result.returncode == 0:
        return True, "already_recorded", None

    acceptance = _run_story_acceptance(repo_root, feature_dir)
    if not acceptance["ok"]:
        return False, "final_story_acceptance_failed", acceptance

    append_result = subprocess.run(
        [
            sys.executable,
            str(repo_root / "scripts" / "pipeline_ledger.py"),
            "append",
            "--file",
            str(ledger_path),
            "--feature-id",
            feature_id,
            "--phase",
            IMPLEMENTATION_PHASE_NAME,
            "--event",
            IMPLEMENTATION_COMPLETED_EVENT,
            "--actor",
            actor,
        ],
        capture_output=True,
        text=True,
    )
    if append_result.returncode != 0:
        return False, "implementation_completed_append_failed", acceptance
    return True, "emitted", acceptance


def _phase_gate(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Check the ledger for open tasks and emit completion once empty."""
    feature_dir = Path(args.feature_dir).resolve()
    tasks_file = feature_dir / "tasks.md"
    repo_root = Path(__file__).resolve().parent.parent
    feature_id = feature_dir.name.split("-", 1)[0]
    reasons: list[str] = []
    implementation_completed_state = "not_applicable"
    acceptance = None

    if not feature_dir.exists():
        reasons.append("missing_feature_dir")

    ledger_path = repo_root / ".speckit" / "task-ledger.jsonl"
    events = task_ledger.read_events(ledger_path)
    errors, feature_states = task_ledger.validate_sequence(events)
    feature_state = feature_states.get(feature_id, task_ledger.FeatureState())
    if errors:
        reasons.append("task_ledger_invalid")

    ordered_task_ids = _ordered_task_ids_from_tasks_file(tasks_file)
    open_task_ids: list[str] = []
    closed_task_ids: list[str] = []
    if ordered_task_ids:
        for task_id in ordered_task_ids:
            task_state = feature_state.tasks.get(task_id, task_ledger.TaskState())
            if task_state.closed:
                closed_task_ids.append(task_id)
            else:
                open_task_ids.append(task_id)
    else:
        for task_id, task_state in feature_state.tasks.items():
            if task_state.closed:
                closed_task_ids.append(task_id)
            else:
                open_task_ids.append(task_id)

    continuation_task_id = open_task_ids[0] if open_task_ids else None

    if not reasons:
        if open_task_ids:
            implementation_completed_state = "continue_open_tasks"
        else:
            emitted, implementation_completed_state, acceptance = _emit_implementation_completed_once(
                repo_root,
                feature_dir=feature_dir,
                feature_id=feature_id,
                actor="codex",
            )
            if not emitted:
                reasons.append(implementation_completed_state)

    payload: dict[str, Any] = {
        "mode": "task_gate",
        "feature_dir": str(feature_dir),
        "feature_id": feature_id,
        "open_task_ids": open_task_ids,
        "closed_task_ids": closed_task_ids,
        "continuation_task_id": continuation_task_id,
        "reasons": reasons,
        "implementation_completed_state": implementation_completed_state,
        "final_story_acceptance": acceptance,
    }
    return _exit_payload(len(reasons) == 0, payload)


def _build_parser() -> argparse.ArgumentParser:
    """Build the implementation gate command-line interface."""
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    task_preflight = subparsers.add_parser(
        "task-preflight", help="Validate per-task prerequisites before coding."
    )
    task_preflight.add_argument("--feature-dir", required=True)
    task_preflight.add_argument("--task-id", required=True)
    task_preflight.add_argument("--tasks-file")
    task_preflight.add_argument("--hud-path")
    task_preflight.add_argument("--json", action="store_true")

    offline_payload = subparsers.add_parser(
        "validate-offline-qa-payload",
        help="Validate offline QA handoff payload schema and required fields.",
    )
    offline_payload.add_argument("--payload-file", required=True)
    offline_payload.add_argument("--json", action="store_true")

    task_evidence = subparsers.add_parser(
        "validate-task-evidence", help="Validate task evidence gates by task kind."
    )
    task_evidence.add_argument("--task-kind", choices=("logic", "module", "integration"), required=True)
    task_evidence.add_argument("--tests-passed", choices=("pass", "fail"), required=True)
    task_evidence.add_argument("--smoke-exit", type=int)
    task_evidence.add_argument("--live-check-exit", type=int)
    task_evidence.add_argument("--state-safety", choices=("pass", "fail", "na"), default="na")
    task_evidence.add_argument(
        "--transaction-integrity", choices=("pass", "fail", "na"), default="na"
    )
    task_evidence.add_argument("--async-safety", choices=("pass", "fail", "na"), default="na")
    task_evidence.add_argument("--observability", choices=("pass", "fail", "na"), default="na")
    task_evidence.add_argument("--json", action="store_true")

    task_gate = subparsers.add_parser("task-gate", help="Check the ledger for open tasks.")
    task_gate.add_argument("--feature-dir", required=True)
    task_gate.add_argument("--json", action="store_true")

    phase_gate = subparsers.add_parser("phase-gate", help=argparse.SUPPRESS)
    phase_gate.add_argument("--feature-dir", required=True)
    phase_gate.add_argument("--phase-name")
    phase_gate.add_argument("--phase-type")
    phase_gate.add_argument("--layer1")
    phase_gate.add_argument("--layer2")
    phase_gate.add_argument("--layer3")
    phase_gate.add_argument("--json", action="store_true")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Execute selected deterministic gate and return a process exit code."""
    parser = _build_parser()
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    if args.subcommand == "task-preflight":
        exit_code, payload = _task_preflight(args)
    elif args.subcommand == "validate-offline-qa-payload":
        exit_code, payload = _offline_qa_payload(args)
    elif args.subcommand == "validate-task-evidence":
        exit_code, payload = _validate_task_evidence(args)
    elif args.subcommand in {"task-gate", "phase-gate"}:
        exit_code, payload = _phase_gate(args)
    else:
        parser.error(f"Unknown subcommand: {args.subcommand}")
        return 2

    _json_print(payload, bool(getattr(args, "json", False)))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
