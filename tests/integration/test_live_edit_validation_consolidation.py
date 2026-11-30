"""Live-backend integration tests for consolidated edit validation and isolation."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from scripts import edit_code, git_pre_commit_lint, hook_posttool_edit_validation
from scripts import workflow_evidence as we

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run a git command inside an isolated temporary repository."""
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_live_inconsistent_multi_file_edit_edit_code_evidence_and_git_hook_fallback(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    """Live E2E: inconsistent edits -> restore -> edit_code evidence reuse -> git hook fallback."""
    assert _run_git(tmp_path, "init").returncode == 0
    assert _run_git(tmp_path, "config", "user.email", "test@example.com").returncode == 0
    assert _run_git(tmp_path, "config", "user.name", "Test User").returncode == 0

    (tmp_path / "src").mkdir(parents=True, exist_ok=True)
    (tmp_path / "tests").mkdir(parents=True, exist_ok=True)
    (tmp_path / "pyproject.toml").write_text("[tool.ruff]\nline-length = 100\n", encoding="utf-8")
    (tmp_path / "uv.lock").write_text("version = 1\n", encoding="utf-8")

    # Give the hook and its entrypoint fixture-local paths for repository discovery.
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    for source in (REPO_ROOT / "scripts").glob("*.py"):
        if source.name == "git_pre_commit_lint.py":
            shutil.copyfile(source, scripts_dir / source.name)
        else:
            (scripts_dir / source.name).symlink_to(source)
    hooks_dir = tmp_path / ".githooks"
    hooks_dir.mkdir()
    shutil.copy2(REPO_ROOT / ".githooks" / "pre-commit", hooks_dir / "pre-commit")
    assert _run_git(tmp_path, "config", "core.hooksPath", str(hooks_dir)).returncode == 0
    if (REPO_ROOT / ".venv").is_dir():
        (tmp_path / ".venv").symlink_to(REPO_ROOT / ".venv", target_is_directory=True)

    alpha = tmp_path / "src" / "alpha.py"
    beta = tmp_path / "src" / "beta.py"
    test_file = tmp_path / "tests" / "test_alpha.py"

    # 1. Temporarily inconsistent multi-file intermediate edit: zero validator failures.
    alpha.write_text('"""Alpha."""\n\nfrom beta import compute\n\ndef run() -> int:\n    """Run."""\n    return compute(2)\n', encoding="utf-8")
    beta.write_text("def broken(:\n", encoding="utf-8")

    monkeypatch.setattr(hook_posttool_edit_validation, "ROOT", tmp_path)
    assert (
        hook_posttool_edit_validation.run_posttool_request(
            {"tool_input": {"paths": [str(alpha), str(beta)]}}
        )
        == []
    )
    assert we.load_changed_paths(tmp_path) == ["src/alpha.py", "src/beta.py"]
    assert not (we.workflow_state_dir(tmp_path) / "freshness.json").exists()

    # 2. Direct commit without evidence on broken file -> pre-commit fallback runs real ruff and rejects.
    assert _run_git(tmp_path, "add", "src/alpha.py", "src/beta.py").returncode == 0
    monkeypatch.setattr(git_pre_commit_lint, "REPO_ROOT", tmp_path)
    assert git_pre_commit_lint.run_pre_commit_lint() != 0

    # 3. Restore consistency and run real edit_code._run_validate twice -> second run reuses evidence.
    alpha.write_text(
        '"""Alpha."""\n\nfrom __future__ import annotations\n\n\ndef run(value: int) -> int:\n    """Return value."""\n    return value\n',
        encoding="utf-8",
    )
    beta.write_text(
        '"""Beta."""\n\nfrom __future__ import annotations\n\n\ndef compute(x: int) -> int:\n    """Double x."""\n    return x * 2\n',
        encoding="utf-8",
    )
    test_file.write_text(
        '"""Alpha test."""\n\n\ndef test_smoke() -> None:\n    """Pass smoke check."""\n    assert True\n',
        encoding="utf-8",
    )
    assert _run_git(tmp_path, "add", "src/alpha.py", "src/beta.py", "tests/test_alpha.py").returncode == 0

    monkeypatch.setattr(edit_code, "REPO_ROOT", tmp_path)
    edit_code._reset_runtime_caches()
    invoked: list[str] = []
    real_run_command = edit_code._run_command

    def tracking_run_command(command: list[str], *, label: str, stdin_payload: str | None = None) -> int:
        """Record real validator executions through edit_code."""
        invoked.append(label)
        return real_run_command(command, label=label, stdin_payload=stdin_payload)

    monkeypatch.setattr(edit_code, "_run_command", tracking_run_command)

    rc1 = edit_code._run_validate(
        ["src/alpha.py", "src/beta.py", "tests/test_alpha.py"],
        [str(test_file)],
        skip_ruff=False,
        skip_pyright=False,
        changed_only=False,
    )
    assert rc1 == 0
    assert invoked == ["pytest_guard", "ruff_check", "pyright", "docstrings"]

    # Second validate on unchanged state must skip every mandatory validator.
    invoked.clear()
    rc2 = edit_code._run_validate(
        ["src/alpha.py", "src/beta.py", "tests/test_alpha.py"],
        [str(test_file)],
        skip_ruff=False,
        skip_pyright=False,
        changed_only=False,
    )
    assert rc2 == 0
    assert invoked == []

    # 4. Pre-commit with exact matching evidence from edit_code skips duplicate ruff.
    capsys.readouterr()
    assert git_pre_commit_lint.run_pre_commit_lint() == 0
    assert "skipping duplicate lint" in capsys.readouterr().out

    # 5. Mutate staged file with a lint error -> mismatched evidence triggers real ruff fallback failure.
    beta.write_text("import unused_mod\n", encoding="utf-8")
    assert _run_git(tmp_path, "add", "src/beta.py").returncode == 0
    assert git_pre_commit_lint.run_pre_commit_lint() != 0

    # 6. Restore the file and commit through the normal sync path with no graph state.
    beta.write_text(
        '"""Beta."""\n\nfrom __future__ import annotations\n\n\ndef compute(x: int) -> int:\n    """Double x."""\n    return x * 2\n',
        encoding="utf-8",
    )
    invoked.clear()
    assert edit_code._run_sync(
        ["src/alpha.py", "src/beta.py", "tests/test_alpha.py"],
        [str(test_file)],
        commit_message="Verify normal edit closeout",
        no_push=True,
        changed_only=False,
    ) == 0
    assert invoked == []
    assert _run_git(tmp_path, "log", "-1", "--format=%s").stdout.strip() == "Verify normal edit closeout"
    assert we.load_changed_paths(tmp_path) == []
    assert not (we.workflow_state_dir(tmp_path) / "freshness.json").exists()


def test_live_bootstrap_session_without_structural_runtime(tmp_path: Path) -> None:
    """Run actual bootstrap in a clean checkout with no graph dependencies."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copyfile(REPO_ROOT / "scripts/bootstrap_session.py", scripts / "bootstrap_session.py")
    shutil.copyfile(REPO_ROOT / "uv_env.py", tmp_path / "uv_env.py")
    restricted_home = tmp_path / "readonly-home"
    restricted_home.mkdir(parents=True, exist_ok=True)
    restricted_home.chmod(stat.S_IRUSR | stat.S_IXUSR)

    env = os.environ.copy()
    env["HOME"] = str(restricted_home)
    env["XDG_CONFIG_HOME"] = str(restricted_home / ".config")
    env["XDG_CACHE_HOME"] = str(restricted_home / ".cache")
    env["XDG_DATA_HOME"] = str(restricted_home / ".local" / "share")
    env.pop("UV_CACHE_DIR", None)

    try:
        result = subprocess.run(
            [sys.executable, str(scripts / "bootstrap_session.py"), "--json"],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )
        assert result.returncode == 0, result.stderr or result.stdout
        cache = tmp_path / ".codegraphcontext/.uv-cache"
        assert json.loads(result.stdout) == {
            "bootstrap_ok": True,
            "scope_path": str(tmp_path),
            "uv_cache_dir": str(cache),
        }
        assert list(cache.parent.iterdir()) == [cache]
        assert list(restricted_home.iterdir()) == []
    finally:
        restricted_home.chmod(stat.S_IRWXU)
