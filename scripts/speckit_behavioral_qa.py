#!/usr/bin/env python3
"""Behavioral QA agent for verifying implementation against acceptance criteria.

Reads task-contract acceptance criteria from tasks.md, runs actual tests for
changed files, and checks for implementation drift against the task contract.

Emits a structured verdict: PASS or FIX_REQUIRED with specific findings.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

VERDICT_PASS = "PASS"
VERDICT_FIX_REQUIRED = "FIX_REQUIRED"


def _run(cmd: list[str], cwd: Path, timeout: int = 300) -> tuple[int, str, str]:
    """Execute a subprocess command and capture output."""
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", f"Command timed out after {timeout}s"


def _json_print(payload: dict[str, Any]) -> None:
    """Print the structured QA result for command callers."""
    print(json.dumps(payload, indent=2, sort_keys=True))


def _read_tasks_acceptance(tasks_file: Path, task_id: str) -> str:
    """Extract task acceptance from tasks.md using the documented fallback order."""
    if not tasks_file.exists():
        return ""

    lines = tasks_file.read_text(encoding="utf-8").splitlines()
    task_idx = -1
    task_line = ""
    for idx, line in enumerate(lines):
        if task_id in line and line.strip().startswith("-"):
            task_idx = idx
            task_line = line.strip()
            break

    if task_idx < 0:
        return ""

    # Find phase bounds
    phase_start = 0
    for idx in range(task_idx, -1, -1):
        if lines[idx].startswith("## "):
            phase_start = idx
            break

    phase_end = len(lines)
    for idx in range(phase_start + 1, len(lines)):
        if lines[idx].startswith("## "):
            phase_end = idx
            break

    phase_lines = lines[phase_start:phase_end]

    acceptance_heading = "### Acceptance Criteria"
    if acceptance_heading in phase_lines:
        heading_idx = phase_lines.index(acceptance_heading)
        acceptance_items: list[str] = []
        for line in phase_lines[heading_idx + 1 :]:
            stripped = line.strip()
            if stripped.startswith("### ") or stripped.startswith("## "):
                break
            if stripped.startswith("- ["):
                break
            if stripped.startswith("- "):
                acceptance_items.append(stripped[2:].strip())
            elif acceptance_items and stripped:
                acceptance_items[-1] = f"{acceptance_items[-1]} {stripped}"
        if acceptance_items:
            return " ".join(acceptance_items)

    for line in phase_lines:
        marker = "**Independent Test**:"
        if marker in line:
            return line.split(marker, 1)[1].strip()

    if task_line:
        synthetic = re.sub(r"^- \[[ xX]\]\s*", "", task_line).strip()
        if synthetic:
            return f"Complete {synthetic}"

    return ""


def _run_tests_for_files(
    repo_root: Path, changed_files: list[str], task_id: str
) -> tuple[bool, list[dict[str, Any]], list[str]]:
    """Run pytest for test files related to changed files."""
    test_runs: list[dict[str, Any]] = []
    warnings: list[str] = []

    # Find test files that might cover the changed files
    test_files: set[str] = set()
    for cf in changed_files:
        if cf.startswith("tests/"):
            test_files.add(cf)
            continue
        # Guess test file from source file
        if cf.startswith("src/"):
            rel = cf[4:]  # strip src/
            parts = rel.split("/")
            module = parts[-1].replace(".py", "")
            # Look for matching test files
            test_path = repo_root / "tests" / "unit" / f"test_{module}.py"
            if test_path.exists():
                test_files.add(str(test_path.relative_to(repo_root)))
            test_path = repo_root / "tests" / "integration" / f"test_{module}.py"
            if test_path.exists():
                test_files.add(str(test_path.relative_to(repo_root)))

    if not test_files:
        warnings.append(f"No test files found for changed files: {changed_files}")
        # Try running pytest with task_id as keyword filter
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-v",
            "-k",
            task_id.lower(),
            "--tb=short",
        ]
        exit_code, stdout, stderr = _run(cmd, cwd=repo_root)
        test_runs.append(
            {
                "command": " ".join(cmd),
                "exit_code": exit_code,
                "output": stdout + (f"\nSTDERR:\n{stderr}" if stderr else ""),
            }
        )
        return exit_code == 0, test_runs, warnings

    for tf in sorted(test_files):
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            tf,
            "-v",
            "--tb=short",
        ]
        exit_code, stdout, stderr = _run(cmd, cwd=repo_root)
        test_runs.append(
            {
                "command": " ".join(cmd),
                "exit_code": exit_code,
                "output": stdout + (f"\nSTDERR:\n{stderr}" if stderr else ""),
            }
        )

    all_passed = all(run["exit_code"] == 0 for run in test_runs)
    return all_passed, test_runs, warnings


def _payload_test_runs(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Return valid payload-supplied test runs when explicit evidence is present."""
    raw_runs = payload.get("test_runs")
    if not isinstance(raw_runs, list):
        return []

    normalized: list[dict[str, Any]] = []
    for run in raw_runs:
        if not isinstance(run, dict):
            return []
        command = run.get("command")
        exit_code = run.get("exit_code")
        output = run.get("output", "")
        if not isinstance(command, str) or not command.strip():
            return []
        if not isinstance(exit_code, int):
            return []
        if not isinstance(output, str):
            return []
        normalized.append(
            {
                "command": command,
                "exit_code": exit_code,
                "output": output,
            }
        )
    return normalized


def _check_file_symbol_changed(
    repo_root: Path, changed_files: list[str], file_symbol: str
) -> tuple[bool, str]:
    """Check whether the task contract's primary edit seam was modified."""
    if not file_symbol:
        return True, "No primary edit seam declared in task contract"

    file_part = file_symbol.split(":")[0].strip()
    if file_part in changed_files:
        return True, f"Primary file {file_part} was modified"

    # Check if any related file was changed
    for cf in changed_files:
        if cf.endswith(file_part.split("/")[-1]):
            return True, f"Related file {cf} was modified"

    return False, f"Primary file {file_part} NOT in changed_files: {changed_files}"


def _check_acceptance_in_diff(
    repo_root: Path, changed_files: list[str], acceptance_criteria: str
) -> tuple[bool, list[str]]:
    """Heuristic check: does the diff plausibly address acceptance criteria?"""
    if not acceptance_criteria:
        return False, ["Missing acceptance criteria in HUD or tasks.md"]

    findings: list[str] = []

    # Extract key nouns/verbs from acceptance criteria
    keywords = set()
    for word in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", acceptance_criteria):
        if len(word) > 3 and word.lower() not in {
            "the", "and", "for", "with", "from", "that", "this", "into", "over",
            "add", "implementation", "deterministic", "behavior", "verified",
        }:
            keywords.add(word.lower())

    # Read changed files and look for keyword matches
    matched_any = False
    eligible_suffixes = (".py", ".md", ".txt", ".json", ".jsonl", ".yaml", ".yml")
    for cf in changed_files:
        if not cf.endswith(eligible_suffixes):
            continue
        path = repo_root / cf
        if not path.exists():
            continue
        content = path.read_text(encoding="utf-8").lower()
        matches = [kw for kw in keywords if kw in content]
        if matches:
            matched_any = True

    if not matched_any:
        findings.append(
            f"Changed files do not appear to address acceptance criteria keywords: {sorted(keywords)[:10]}"
        )

    return len(findings) == 0, findings


def main(argv: list[str] | None = None) -> int:
    """Evaluate a QA payload and record the observed attempt when tracing is active."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload-file", required=True)
    parser.add_argument("--result-file")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    payload_path = Path(args.payload_file).resolve()
    result_path = Path(args.result_file) if args.result_file else None

    findings: list[str] = []
    warnings: list[str] = []
    test_runs: list[dict[str, Any]] = []

    result: dict[str, Any] = {
        "mode": "behavioral_qa",
        "payload_file": str(payload_path),
        "verdict": VERDICT_FIX_REQUIRED,
        "findings": findings,
        "warnings": warnings,
        "test_runs": test_runs,
    }

    # Read payload
    try:
        payload = json.loads(payload_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        findings.append(f"Invalid payload: {exc}")
        _json_print(result)
        if result_path:
            result_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
        return 1

    feature_id = payload.get("feature_id", "")
    task_id = payload.get("task_id", "")
    result["feature_id"] = feature_id
    result["task_id"] = task_id

    measurement = None
    if os.environ.get("BENCHMARK_WORKFLOW_LOG"):
        from benchmark_execution.workflow_events import begin_workflow_event

        attempt = payload.get("attempt")
        if type(attempt) is int and attempt > 0:
            measurement = begin_workflow_event("qa.attempt", attempt=attempt)
        else:
            measurement = begin_workflow_event("qa.attempt")

    # Resolve feature directory
    specs_root = repo_root / "specs"
    feature_dirs = list(specs_root.glob(f"{feature_id}-*"))
    if not feature_dirs:
        findings.append(f"Feature directory not found for {feature_id}")
        _json_print(result)
        if result_path:
            result_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
        if measurement is not None:
            measurement.finish(exit_code=1, verdict=VERDICT_FIX_REQUIRED)
        return 1

    feature_dir = feature_dirs[0]
    tasks_file = feature_dir / "tasks.md"

    story_tasks = payload.get("story_tasks") or [task_id]
    acceptance = "\n".join(dict.fromkeys(
        _read_tasks_acceptance(tasks_file, member) for member in story_tasks
    )).strip()
    file_symbol = str(payload.get("file_symbol", "")).strip()

    if not acceptance:
        findings.append("MISSING_ACCEPTANCE_CRITERIA: No acceptance criteria found in tasks.md")

    # Check changed files
    changed_files = payload.get("changed_files", [])
    if not changed_files:
        findings.append("MISSING_CHANGED_FILES: No changed files in payload")

    # Check if primary file was modified
    if file_symbol and changed_files:
        symbol_ok, symbol_msg = _check_file_symbol_changed(repo_root, changed_files, file_symbol)
        if not symbol_ok:
            findings.append(f"IMPLEMENTATION_DRIFT: {symbol_msg}")
        else:
            warnings.append(f"primary_edit_seam_check: {symbol_msg}")

    # Check acceptance criteria against diff
    if acceptance and changed_files:
        ac_ok, ac_findings = _check_acceptance_in_diff(repo_root, changed_files, acceptance)
        findings.extend(ac_findings)

    # Prefer explicit payload test evidence when present; otherwise discover tests from changed files.
    payload_runs = _payload_test_runs(payload)
    if payload_runs:
        test_runs.extend(payload_runs)
        warnings.append("Used payload-supplied test_runs for behavioral QA evidence.")
        if any(run["exit_code"] != 0 for run in payload_runs):
            findings.append("TESTS_FAILED: One or more payload test runs failed")
    elif changed_files:
        tests_passed, runs, test_warnings = _run_tests_for_files(repo_root, changed_files, task_id)
        test_runs.extend(runs)
        warnings.extend(test_warnings)
        if not tests_passed:
            findings.append("TESTS_FAILED: One or more test runs failed")
    else:
        findings.append("MISSING_TEST_EVIDENCE: No changed files to test")

    # Determine verdict
    if not findings:
        result["verdict"] = VERDICT_PASS
        warnings.append("Behavioral QA passed: acceptance criteria, file changes, and tests verified.")

    result["findings"] = findings
    result["warnings"] = warnings
    result["test_runs"] = test_runs
    result["acceptance_criteria"] = acceptance
    result["file_symbol"] = file_symbol

    _json_print(result)

    if result_path:
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")

    exit_code = int(result["verdict"] != VERDICT_PASS)
    if measurement is not None:
        measurement.finish(exit_code=exit_code, verdict=result["verdict"])
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
