"""Contract checks for the session bootstrap result."""

import os
from pathlib import Path

import pytest

import scripts.bootstrap_session as bootstrap_session


def test_bootstrap_session_sets_uv_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Pin the caller's repo-local cache and report the requested scope."""
    cache = tmp_path / ".uv-cache"
    monkeypatch.setenv("UV_CACHE_DIR", str(cache))
    summary = bootstrap_session.bootstrap_session(tmp_path)
    assert os.environ["UV_CACHE_DIR"] == str(cache)
    assert cache.is_dir()
    assert summary == {"uv_cache_dir": str(cache), "scope_path": str(tmp_path), "bootstrap_ok": True}


def test_bootstrap_session_reports_cache_errors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """Return an actionable failure when the cache path is already a file."""
    invalid_cache = tmp_path / "existing-file"
    invalid_cache.touch()
    monkeypatch.setenv("UV_CACHE_DIR", str(invalid_cache))
    assert bootstrap_session.main(["--scope", str(tmp_path), "--json"]) == 1
    captured = capsys.readouterr()
    assert str(invalid_cache) in captured.err
    assert '"bootstrap_ok":false' in captured.out
