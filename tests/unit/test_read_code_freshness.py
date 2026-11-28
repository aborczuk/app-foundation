"""Regression tests for Feature 060 CodeGraphContext freshness enforcement."""

from __future__ import annotations

import subprocess
from pathlib import Path

from scripts import read_code_health
from scripts import workflow_evidence as evidence


def test_ensure_codegraph_fresh_skips_when_no_scope_is_stale(tmp_path: Path, monkeypatch) -> None:
    """An already-current graph should not spawn an indexing subprocess."""
    monkeypatch.setattr(evidence, "stale_scopes_for_backend", lambda root, backend: [])
    monkeypatch.setattr(
        read_code_health.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unexpected refresh")),
    )

    assert read_code_health.ensure_codegraph_fresh_for_read(tmp_path) is True


def test_ensure_codegraph_fresh_refreshes_and_marks_scope_current(tmp_path: Path, monkeypatch) -> None:
    """A stale scope should refresh once and persist current freshness evidence."""
    (tmp_path / "src").mkdir()
    monkeypatch.setattr(evidence, "stale_scopes_for_backend", lambda root, backend: ["src"])
    monkeypatch.setattr(evidence, "repo_local_tool_env", lambda root: {})
    monkeypatch.setattr(read_code_health, "codegraph_current_edit_signature", lambda root: "sig")
    marked: list[tuple[str, str]] = []
    monkeypatch.setattr(
        evidence,
        "mark_scope_current",
        lambda root, *, backend, scope, edit_signature: marked.append((backend, scope)),
    )
    monkeypatch.setattr(
        read_code_health.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args=args, returncode=0, stdout="ok", stderr=""),
    )

    assert read_code_health.ensure_codegraph_fresh_for_read(tmp_path) is True
    assert marked == [("codegraph", "src")]


def test_ensure_codegraph_fresh_fails_closed(tmp_path: Path, monkeypatch) -> None:
    """A failed CGC refresh should mark the scope unverifiable and reject the read."""
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(evidence, "stale_scopes_for_backend", lambda root, backend: ["scripts"])
    monkeypatch.setattr(evidence, "repo_local_tool_env", lambda root: {})
    monkeypatch.setattr(read_code_health, "codegraph_current_edit_signature", lambda root: "sig")
    marked: list[str] = []
    monkeypatch.setattr(
        evidence,
        "mark_scope_unverifiable",
        lambda root, *, backend, scope, error: marked.append(scope),
    )
    monkeypatch.setattr(
        read_code_health.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="locked"),
    )

    assert read_code_health.ensure_codegraph_fresh_for_read(tmp_path) is False
    assert marked == ["scripts"]
