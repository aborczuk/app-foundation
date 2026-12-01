"""Unit tests for pytest_guard wrapper behavior."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path


def _load_module():
    """Load the pytest_guard script as an importable module."""
    script_path = Path(__file__).resolve().parents[2] / "scripts" / "pytest_guard.py"
    spec = importlib.util.spec_from_file_location("pytest_guard", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_external_target_uses_its_interpreter_cwd_and_logs(tmp_path, capsys) -> None:
    """Run and find pytest logs in the selected checkout."""
    guard = _load_module()
    target = tmp_path / "target"
    python = target / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text('#!/bin/sh\nprintf "cwd=%s\\n" "$PWD"\nprintf "%s\\n" "$@"\n')
    python.chmod(0o755)

    assert guard.main(["--target-root", str(target), "run", "--", "test_example.py"]) == 0
    capsys.readouterr()
    assert guard.main(["--target-root", str(target), "show", "--latest", "--full"]) == 0
    output = capsys.readouterr().out
    assert f"cwd={target}\n" in output
    assert "-m\npytest\n" in output
    assert "test_example.py\n" in output


def test_build_pytest_command_strips_override_flags(monkeypatch) -> None:
    """Keep guarded output and failure flags when callers supply overrides."""
    guard = _load_module()
    monkeypatch.setattr(guard.shutil, "which", lambda name: "/usr/bin/uv")

    command = guard._build_pytest_command(
        ["--", "-vv", "--tb=long", "--maxfail=5", "tests/unit/test_hook_enforce_code_reads.py"]
    )

    assert command[:4] == ["uv", "run", "--no-sync", "pytest"]
    assert "-q" in command
    assert "--tb=short" in command
    assert "--maxfail=1" in command
    assert "--tb=long" not in command
    assert "--maxfail=5" not in command
    assert "-vv" not in command


def test_run_writes_full_log_and_prints_first_failure(monkeypatch, tmp_path: Path, capsys) -> None:
    """Keep full failure details in the log and cap the terminal output."""
    monkeypatch.delenv("UV_CACHE_DIR", raising=False)
    monkeypatch.setenv("PYTEST_GUARD_MAX_FIRST_FAILURE_LINES", "3")
    guard = _load_module()
    failure_output = "\n".join(
        [
            "============================= test session starts =============================",
            "FAILURES",
            "________________________ test_first ________________________",
            "E   AssertionError: boom",
            "E   detail line 1",
            "E   detail line 2",
            "E   detail line 3",
            "________________________ test_second ________________________",
            "E   AssertionError: second",
            "=========================== short test summary info ============================",
            "FAILED tests/unit/test_sample.py::test_first - AssertionError: boom",
            "============================== 1 failed in 0.10s ==============================",
        ]
    )

    monkeypatch.setattr(guard, "_build_pytest_command", lambda args: ["pytest", "dummy"])
    seen_envs: list[dict[str, str]] = []
    monkeypatch.setattr(
        guard.subprocess,
        "run",
        lambda *args, **kwargs: seen_envs.append(kwargs["env"]) or subprocess.CompletedProcess(
            args=["pytest"], returncode=1, stdout=failure_output, stderr=""
        ),
    )

    exit_code = guard.main(
        [
            "run",
            "--log-dir",
            str(tmp_path),
            "--run-id",
            "abc",
            "--",
            "tests/unit/test_sample.py",
        ]
    )
    stdout = capsys.readouterr().out

    assert exit_code == 1
    logs = sorted(tmp_path.glob("*.log"))
    assert len(logs) == 1
    assert logs[0].read_text(encoding="utf-8") == failure_output
    assert "pytest_guard: exit_code=1" in stdout
    assert "summary:" in stdout
    assert "--- first_failure ---" in stdout
    assert "test_first" in stdout
    assert "... first_failure truncated by pytest_guard" in stdout
    assert "test_second" not in stdout
    assert seen_envs
    assert seen_envs[0]["UV_CACHE_DIR"] == str(Path(__file__).resolve().parents[2] / ".codegraphcontext" / ".uv-cache")


def test_show_latest_prints_compact_log_by_default(tmp_path: Path, capsys) -> None:
    """Summarize the latest log by default."""
    guard = _load_module()
    log_dir = tmp_path / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "pytest-20260101T000000Z-sample.log"
    log_file.write_text("full output line\n", encoding="utf-8")

    exit_code = guard.main(["show", "--log-dir", str(log_dir), "--latest"])
    stdout = capsys.readouterr().out

    assert exit_code == 0
    assert "summary: full output line" in stdout
    assert f"log_file: {log_file}" in stdout


def test_show_latest_with_full_prints_full_log(tmp_path: Path, capsys) -> None:
    """Display the full log when requested."""
    guard = _load_module()
    log_dir = tmp_path / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "pytest-20260101T000000Z-sample.log"
    log_file.write_text("full output line\n", encoding="utf-8")

    exit_code = guard.main(["show", "--log-dir", str(log_dir), "--latest", "--full"])
    stdout = capsys.readouterr().out

    assert exit_code == 0
    assert stdout == "full output line\n"


def test_run_serializes_opt_in_live_pytest_runs(monkeypatch, tmp_path: Path) -> None:
    """Take the live-test lock for an opted-in run."""
    guard = _load_module()
    monkeypatch.setenv("SPECKIT_RUN_LIVE_MCP_PERSISTENCE_TESTS", "1")
    monkeypatch.setattr(guard, "_build_pytest_command", lambda args: ["pytest", "dummy"])
    monkeypatch.setattr(
        guard.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args=["pytest"], returncode=0, stdout="", stderr=""),
    )
    flock_calls: list[int] = []

    monkeypatch.setattr(
        guard.fcntl,
        "flock",
        lambda fileno, operation: flock_calls.append(operation),
    )

    exit_code = guard.main(["run", "--log-dir", str(tmp_path), "--", "tests/integration/test_sample.py"])

    assert exit_code == 0
    assert flock_calls == [guard.fcntl.LOCK_EX, guard.fcntl.LOCK_UN]


def test_run_skips_live_lock_for_normal_pytest_runs(monkeypatch, tmp_path: Path) -> None:
    """Keep ordinary pytest runs outside the live-test lock."""
    guard = _load_module()
    monkeypatch.delenv("SPECKIT_RUN_LIVE_MCP_PERSISTENCE_TESTS", raising=False)
    monkeypatch.setattr(guard, "_build_pytest_command", lambda args: ["pytest", "dummy"])
    monkeypatch.setattr(
        guard.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args=["pytest"], returncode=0, stdout="", stderr=""),
    )
    flock_calls: list[int] = []

    monkeypatch.setattr(
        guard.fcntl,
        "flock",
        lambda fileno, operation: flock_calls.append(operation),
    )

    exit_code = guard.main(["run", "--log-dir", str(tmp_path), "--", "tests/unit/test_sample.py"])

    assert exit_code == 0
    assert flock_calls == []
