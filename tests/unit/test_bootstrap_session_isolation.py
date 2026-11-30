"""Contract checks for repo-local isolation of the legacy structural runtime."""

from __future__ import annotations

import os
from pathlib import Path

from scripts import cgc_safe_index, hook_refresh_indexes


def test_cgc_safe_index_prepare_environment_isolates_home_and_xdg_inside_repo(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """cgc_safe_index._prepare_environment must isolate HOME and XDG_* inside repo .codegraphcontext."""
    monkeypatch.setenv("HOME", "/Users/outside-sandbox-user")
    monkeypatch.setenv("XDG_CONFIG_HOME", "/Users/outside-sandbox-user/.config")
    monkeypatch.setenv("XDG_CACHE_HOME", "/Users/outside-sandbox-user/.cache")

    cgc_safe_index._prepare_environment(tmp_path)
    cgc_root = (tmp_path / ".codegraphcontext").resolve()

    for var in ("HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "CODEGRAPH_CONTEXT_DIR"):
        resolved = Path(os.environ[var]).resolve()
        assert str(resolved).startswith(str(cgc_root)), f"{var}={resolved} escaped {cgc_root}"
        assert "outside-sandbox-user" not in str(resolved)


def test_hook_refresh_env_isolates_home_inside_repo(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """The legacy refresh hook isolates HOME inside the checkout."""
    monkeypatch.setenv("HOME", "/Users/outside-sandbox-user")

    cgc_root = (tmp_path / ".codegraphcontext").resolve()
    refresh_env = hook_refresh_indexes._refresh_env(root=tmp_path)
    assert Path(refresh_env["HOME"]).resolve().is_relative_to(cgc_root)
