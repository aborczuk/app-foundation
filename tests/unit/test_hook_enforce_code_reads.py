from __future__ import annotations

import json
import os
import subprocess
import sys


def _run_hook(command: str, *, max_lines: str | None = None) -> str:
    """Run the code-read hook and return its stdout payload."""
    payload = {"tool_input": {"command": command}}
    env = os.environ.copy()
    if max_lines is None:
        env.pop("SPECKIT_READ_CODE_MAX_LINES", None)
    else:
        env["SPECKIT_READ_CODE_MAX_LINES"] = max_lines
    result = subprocess.run(
        [sys.executable, "scripts/hook_enforce_code_reads.py"],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        check=True,
        env=env,
    )
    return result.stdout.strip()


def test_read_code_window_limit_comes_from_env_var() -> None:
    """The hook should derive its deny message from the configured helper limit."""
    stdout = _run_hook(
        "uv run python scripts/read_code.py window scripts/read_code.py 1 13",
        max_lines="12",
    )

    assert stdout
    decision = json.loads(stdout)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    assert "over 12 lines are denied" in decision["permissionDecisionReason"]


def test_read_code_window_default_limit_is_350_lines() -> None:
    """Allow a 350-line window and deny a 351-line window by default."""
    assert _run_hook(
        "uv run python scripts/read_code.py window scripts/read_code.py 1 350",
    ) == ""

    stdout = _run_hook(
        "uv run python scripts/read_code.py window scripts/read_code.py 1 351",
    )

    assert stdout
    decision = json.loads(stdout)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    assert "over 350 lines are denied" in decision["permissionDecisionReason"]


def test_read_code_window_limit_uses_bounded_span_not_end_line() -> None:
    """A later window under the limit should not be denied just because the end line is large."""
    stdout = _run_hook(
        "uv run python scripts/read_code.py window scripts/read_code.py 81 119",
        max_lines="80",
    )

    assert stdout == ""


def test_read_code_window_limit_denies_actual_span_over_limit() -> None:
    """The hook should deny windows whose computed span exceeds the configured limit."""
    stdout = _run_hook(
        "uv run python scripts/read_code.py window scripts/read_code.py 81 161",
        max_lines="80",
    )

    assert stdout
    decision = json.loads(stdout)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    assert "over 80 lines are denied" in decision["permissionDecisionReason"]


def test_direct_code_file_read_guidance_points_to_bounded_reader_and_rg() -> None:
    """Offer a bounded command for a known file and focused rg for discovery."""
    read_token = "ca" + "t"
    stdout = _run_hook(f"{read_token} scripts/read_code.py")

    assert stdout
    decision = json.loads(stdout)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    reason = decision["permissionDecisionReason"]
    assert "rg -n" in reason
    assert "semble" not in reason
    assert "window " in reason
    assert reason.index("window ") < reason.index("rg -n")


def test_focused_rg_pipeline_is_allowed_for_large_source_file() -> None:
    """A focused rg search stays allowed when its result is piped through head."""
    stdout = _run_hook("rg -n 'def main' scripts/hook_enforce_code_reads.py | head -20")

    assert stdout == ""


def test_broad_root_scan_guidance_points_to_focused_search() -> None:
    """Broad root scans should point agents to focused search or scoped inventories."""
    stdout = _run_hook("find . -name '*.py'")

    assert stdout
    decision = json.loads(stdout)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    assert "rg -n" in decision["permissionDecisionReason"]
