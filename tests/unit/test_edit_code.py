"""Unit tests for the edit-code deterministic workflow helper."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import TypedDict


class _RunCall(TypedDict):
    cmd: list[str]
    input: str | None


def _load_module(module_name: str, script_name: str):
    """Import a repository script by filename for testing."""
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


edit_code = _load_module("edit_code", "edit_code.py")


def _completed(returncode: int, *, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess[str]:
    """Create a subprocess result with the supplied status and output."""
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


def test_validate_runs_pytest_guard_ruff_and_pyright(monkeypatch) -> None:
    """Check that validation dispatches the configured validators."""
    calls: list[_RunCall] = []
    evidence = edit_code._workflow_evidence()
    monkeypatch.setattr(evidence, "has_valid_evidence", lambda *a, **kw: False)
    monkeypatch.setattr(evidence, "record_validation_evidence", lambda *a, **kw: None)

    def fake_run(cmd, **kwargs):
        """Record each validation command and report success."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "validate",
            "--paths",
            "scripts/read_code.py",
            "AGENTS.md",
            "--tests",
            "tests/unit/test_read_code_index_refresh.py",
            "--all-paths",
        ]
    )

    assert exit_code == 0
    assert calls[0]["cmd"] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/pytest_guard.py",
        "run",
        "--",
        "-q",
        "--maxfail=1",
        "--tb=short",
        "tests/unit/test_read_code_index_refresh.py",
    ]
    assert calls[1]["cmd"] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/ruff_guard.py",
        "scripts/read_code.py",
    ]
    assert calls[2]["cmd"] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/pyright_guard.py",
        "scripts/read_code.py",
    ]


def test_refresh_routes_through_hook_refresh_indexes(monkeypatch) -> None:
    """Check the manual refresh command uses the index refresh script."""
    calls: list[_RunCall] = []
    evidence = edit_code._workflow_evidence()
    monkeypatch.setattr(evidence, "has_valid_evidence", lambda *a, **kw: False)
    monkeypatch.setattr(evidence, "record_validation_evidence", lambda *a, **kw: None)

    def fake_run(cmd, **kwargs):
        """Report one changed path and capture the refresh command."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        if cmd[:3] == ["git", "status", "--porcelain"]:
            return _completed(0, stdout=" M scripts/read_code.py\n")
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "refresh",
            "--paths",
            "scripts/read_code.py",
            "AGENTS.md",
        ]
    )

    assert exit_code == 0
    assert calls[0]["cmd"] == [
        "git",
        "status",
        "--porcelain",
        "--untracked-files=normal",
        "--",
        "scripts/read_code.py",
        "AGENTS.md",
    ]
    assert calls[1]["cmd"] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/hook_refresh_indexes.py",
    ]
    payload = json.loads(str(calls[1]["input"]))
    assert payload == {"tool_input": {"paths": ["scripts/read_code.py", "AGENTS.md"]}}


def test_sync_validates_and_commits_without_refresh_or_push(monkeypatch) -> None:
    """Verify closeout reaches Git without refreshing CodeGraph."""
    calls: list[_RunCall] = []
    evidence = edit_code._workflow_evidence()
    monkeypatch.setattr(evidence, "has_valid_evidence", lambda *a, **kw: False)
    monkeypatch.setattr(evidence, "record_validation_evidence", lambda *a, **kw: None)
    monkeypatch.setattr(evidence, "clear_changed_paths", lambda *a, **kw: None)

    status_calls = {"count": 0}

    def fake_run(cmd, **kwargs):
        """Report one changed path and simulate staging it."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        if cmd[:3] == ["git", "status", "--porcelain"]:
            status_calls["count"] += 1
            return _completed(0, stdout=" M scripts/read_code.py\n")
        if cmd[:3] == ["git", "diff", "--cached"]:
            return _completed(0, stdout="scripts/read_code.py\n")
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "sync",
            "--paths",
            "scripts/read_code.py",
            "--tests",
            "tests/unit/test_read_code_index_refresh.py",
            "--commit-message",
            "test commit",
            "--no-push",
        ]
    )

    assert exit_code == 0
    assert calls[0]["cmd"] == [
        "git",
        "status",
        "--porcelain",
        "--untracked-files=normal",
    ]
    assert calls[1]["cmd"][:7] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/pytest_guard.py",
        "run",
        "--",
    ]
    assert calls[2]["cmd"][:5] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/ruff_guard.py",
    ]
    assert calls[3]["cmd"][:5] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/pyright_guard.py",
    ]
    assert calls[4]["cmd"][:5] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/validate_python_docstrings.py",
    ]
    assert calls[5]["cmd"] == ["git", "add", "scripts/read_code.py"]
    assert calls[6]["cmd"] == [
        "git",
        "diff",
        "--cached",
        "--name-only",
        "--",
        "scripts/read_code.py",
    ]
    assert calls[7]["cmd"] == ["git", "commit", "-m", "test commit"]
    assert len(calls) == 8
    assert status_calls["count"] == 1


def test_refresh_skips_when_paths_are_clean(monkeypatch, capsys) -> None:
    """Check that a clean path skips manual refresh."""
    calls: list[_RunCall] = []

    def fake_run(cmd, **kwargs):
        """Capture commands and return an empty Git status."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        if cmd[:3] == ["git", "status", "--porcelain"]:
            return _completed(0, stdout="")
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(["refresh", "--paths", "scripts/read_code.py"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "refresh_indexes skipped" in captured.out
    assert calls == [
        {
            "cmd": [
                "git",
                "status",
                "--porcelain",
                "--untracked-files=normal",
                "--",
                "scripts/read_code.py",
            ],
            "input": None,
        }
    ]


def test_sync_skips_when_paths_are_clean(monkeypatch, capsys) -> None:
    """Check that closeout skips a clean path."""
    calls: list[_RunCall] = []

    def fake_run(cmd, **kwargs):
        """Capture commands and return an empty Git status."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        if cmd[:3] == ["git", "status", "--porcelain"]:
            return _completed(0, stdout="")
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "sync",
            "--paths",
            "scripts/read_code.py",
            "--tests",
            "tests/unit/test_read_code_index_refresh.py",
            "--commit-message",
            "noop",
            "--no-push",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "sync skipped: nothing changed in requested paths" in captured.out
    assert calls[0]["cmd"] == [
        "git",
        "status",
        "--porcelain",
        "--untracked-files=normal",
    ]
    assert len(calls) == 1


def test_sync_retries_git_add_on_index_lock(monkeypatch) -> None:
    """Check that staging retries after a transient index lock."""
    calls: list[_RunCall] = []
    add_attempts = {"count": 0}

    def fake_run(cmd, **kwargs):
        """Simulate a transient lock during the first staging attempt."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        if cmd[:3] == ["git", "status", "--porcelain"]:
            return _completed(0, stdout=" M scripts/read_code.py\n")
        if cmd[:2] == ["git", "add"]:
            add_attempts["count"] += 1
            if add_attempts["count"] == 1:
                return _completed(128, stderr="fatal: Unable to create '.git/index.lock': Operation not permitted")
            return _completed(0)
        if cmd[:3] == ["git", "diff", "--cached"]:
            return _completed(0, stdout="scripts/read_code.py\n")
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "sync",
            "--paths",
            "scripts/read_code.py",
            "--tests",
            "tests/unit/test_read_code_index_refresh.py",
            "--commit-message",
            "retry add",
            "--no-push",
        ]
    )

    assert exit_code == 0
    assert add_attempts["count"] == 2


def test_sync_verdict_pass_runs_closeout_docs_and_amend(monkeypatch) -> None:
    """Check that a passing verdict updates closeout docs and amends the commit."""
    calls: list[_RunCall] = []

    def fake_run(cmd, **kwargs):
        """Capture closeout commands and return a synthetic commit hash."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        if cmd[:3] == ["git", "rev-parse", "HEAD"]:
            return _completed(0, stdout="abcdef1234567890\n")
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "sync",
            "--paths",
            "scripts/read_code.py",
            "--tests",
            "tests/unit/test_read_code_index_refresh.py",
            "--commit-message",
            "closeout docs",
            "--no-push",
            "--verdict-pass",
            "--feature-id",
            "026-test-spec",
            "--task-id",
            "T001",
        ]
    )

    assert exit_code == 0
    assert calls[0]["cmd"] == ["git", "rev-parse", "HEAD"]
    assert calls[1]["cmd"] == [
        sys.executable,
        "scripts/speckit_closeout_task.py",
        "--feature-id",
        "026-test-spec",
        "--task-id",
        "T001",
        "--tasks-file",
        str((Path(__file__).resolve().parents[2] / "specs" / "026-test-spec" / "tasks.md")),
        "--ledger-file",
        str((Path(__file__).resolve().parents[2] / ".speckit" / "task-ledger.jsonl")),
        "--commit-sha",
        "abcdef1234567890",
        "--qa-run-id",
        "generative-pass-abcdef12",
        "--json",
    ]
    assert calls[2]["cmd"] == [
        sys.executable,
        "scripts/speckit_implement_docs.py",
        "--feature-dir",
        str(Path(__file__).resolve().parents[2] / "specs" / "026-test-spec"),
        "--entry-id",
        "T001",
        "--runbook-note",
        "Closed out T001 at abcdef12 with qa_run_id=generative-pass-abcdef12.",
        "--decision-entry",
        "Recorded closeout for T001; commit=abcdef1234567890; qa_run_id=generative-pass-abcdef12.",
        "--json",
    ]
    assert calls[3]["cmd"] == [
        "git",
        "add",
        "specs/026-test-spec/tasks.md",
        "specs/026-test-spec/quickstart.md",
    ]
    assert calls[4]["cmd"] == ["git", "commit", "--amend", "--no-edit"]
    assert len(calls) == 5


def test_validate_changed_only_limits_lint_and_type_checks(monkeypatch, capsys) -> None:
    """Check that lint and type checking are scoped to changed files."""
    calls: list[_RunCall] = []
    evidence = edit_code._workflow_evidence()
    monkeypatch.setattr(evidence, "has_valid_evidence", lambda *a, **kw: False)
    monkeypatch.setattr(evidence, "record_validation_evidence", lambda *a, **kw: None)

    def fake_run(cmd, **kwargs):
        """Capture validator calls and return the fixture Git status."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        if cmd[:3] == ["git", "status", "--porcelain"]:
            return _completed(
                0,
                stdout=(
                    " M scripts/read_code.py\n"
                    " M AGENTS.md\n"
                ),
            )
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "validate",
            "--paths",
            "scripts/read_code.py",
            "AGENTS.md",
            "--tests",
            "tests/unit/test_read_code_index_refresh.py",
            "--changed-only",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "2 changed path(s)" in captured.out
    assert calls[0]["cmd"] == [
        "git",
        "status",
        "--porcelain",
        "--untracked-files=normal",
        "--",
        "scripts/read_code.py",
        "AGENTS.md",
    ]
    assert calls[1]["cmd"] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/pytest_guard.py",
        "run",
        "--",
        "-q",
        "--maxfail=1",
        "--tb=short",
        "tests/unit/test_read_code_index_refresh.py",
    ]
    assert calls[2]["cmd"] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/ruff_guard.py",
        "scripts/read_code.py",
    ]
    assert calls[3]["cmd"] == [
        "uv",
        "run",
        "--no-sync",
        "python",
        "scripts/pyright_guard.py",
        "scripts/read_code.py",
    ]


def test_validate_skips_pytest_for_non_runtime_paths(monkeypatch, capsys) -> None:
    """Check that non-runtime paths skip pytest."""
    calls: list[_RunCall] = []

    def fake_run(cmd, **kwargs):
        """Capture validation commands and report success."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "validate",
            "--paths",
            "README.md",
            "constitution.md",
            "--tests",
            "tests/unit/test_read_code_index_refresh.py",
            "--all-paths",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "pytest_guard skipped" in captured.out
    assert calls == []


def test_sync_warns_for_unrelated_dirty_paths(monkeypatch, capsys) -> None:
    """Check that closeout warns about changes outside its scope."""
    calls: list[_RunCall] = []

    def fake_run(cmd, **kwargs):
        """Return Git status for scoped and unscoped queries."""
        calls.append({"cmd": list(cmd), "input": kwargs.get("input")})
        if cmd[:3] == ["git", "status", "--porcelain"]:
            if "--" in cmd:
                return _completed(0, stdout=" M scripts/read_code.py\n")
            return _completed(0, stdout=" M scripts/read_code.py\n M README.md\n")
        if cmd[:3] == ["git", "diff", "--cached"]:
            return _completed(0, stdout="scripts/read_code.py\n")
        return _completed(0)

    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code.main(
        [
            "sync",
            "--paths",
            "scripts/read_code.py",
            "--tests",
            "tests/unit/test_read_code_index_refresh.py",
            "--commit-message",
            "warn unrelated",
            "--no-push",
        ]
    )
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "unrelated dirty paths detected outside requested scope" in captured.err
    assert "README.md" in captured.err


def test_run_command_defaults_repo_local_uv_cache(monkeypatch) -> None:
    """Check that commands default to the repository-local uv cache."""
    seen_env: dict[str, str] = {}

    def fake_run(cmd, **kwargs):
        """Capture the subprocess environment for inspection."""
        nonlocal seen_env
        env = kwargs.get("env")
        if isinstance(env, dict):
            seen_env = dict(env)
        return _completed(0)

    monkeypatch.delenv("UV_CACHE_DIR", raising=False)
    monkeypatch.setattr(edit_code.subprocess, "run", fake_run)

    exit_code = edit_code._run_command(["uv", "run", "--no-sync", "python", "--version"], label="probe")

    assert exit_code == 0
    assert seen_env["UV_CACHE_DIR"] == str(edit_code.REPO_ROOT / ".codegraphcontext" / ".uv-cache")


def test_run_command_hides_full_command_by_default(monkeypatch, capsys) -> None:
    """Check that default logging uses the command label."""
    monkeypatch.delenv(edit_code.EDIT_CODE_VERBOSE_ENV, raising=False)
    monkeypatch.setattr(edit_code.subprocess, "run", lambda *args, **kwargs: _completed(0))

    exit_code = edit_code._run_command(["uv", "run", "--no-sync", "python", "--version"], label="probe")
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "[edit-code] probe" in captured.out
    assert "[edit-code] cmd:" not in captured.out


def test_run_command_shows_full_command_in_verbose_mode(monkeypatch, capsys) -> None:
    """Check that verbose logging includes the full command."""
    monkeypatch.setenv(edit_code.EDIT_CODE_VERBOSE_ENV, "1")
    monkeypatch.setattr(edit_code.subprocess, "run", lambda *args, **kwargs: _completed(0))

    exit_code = edit_code._run_command(["uv", "run", "--no-sync", "python", "--version"], label="probe")
    captured = capsys.readouterr()

    assert exit_code == 0
    assert "[edit-code] cmd: uv run --no-sync python --version" in captured.out


def test_paths_outside_repo_are_rejected(tmp_path: Path, capsys) -> None:
    """Check that refresh rejects paths outside the repository."""
    outside = tmp_path / "outside.py"
    outside.write_text("print('x')\n", encoding="utf-8")

    exit_code = edit_code.main(
        [
            "refresh",
            "--paths",
            str(outside),
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "outside repo root" in captured.err
