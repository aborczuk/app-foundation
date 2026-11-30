"""Contract tests for projecting native CodeGraph MCP responses."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts import read_code_native


def test_find_exact_and_ranked_candidates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    """Preserve exact matching and shortlist navigation against contained paths."""
    native = Mock(return_value=(0, "\n\n".join([
        "**controller_helper** (function)\nother.py:3",
        "**controller** (function)\napp.py:9",
        "**controller** (function)\n../outside.py:1",
    ])))
    monkeypatch.setattr(read_code_native, "query", native)
    assert read_code_native.run("find", ["name", "controller", "--show-shortlist"], tmp_path) == 0
    output = capsys.readouterr().out
    assert f"location: {tmp_path}/app.py:9" in output
    assert "match_index: 0/0" in output
    assert "controller_helper" not in output
    assert "outside.py" not in output
    assert read_code_native.run("find", ["pattern", "controller", "--next-candidate"], tmp_path) == 0
    assert "match_index: 1/1" in capsys.readouterr().out
    native.assert_called_with(tmp_path, "search", {"query": "controller"})


def test_callers_preserves_pending_notice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    """Keep native freshness text and forward query constraints."""
    notice = "Pending synchronization: app.py"
    native = Mock(return_value=(0, f"{notice}\n\n- controller (function) - app.py:9"))
    monkeypatch.setattr(read_code_native, "query", native)
    assert read_code_native.run("analyze", ["callers", "target", "--file", "app.py", "--limit", "3"], tmp_path) == 0
    output = capsys.readouterr().out
    assert notice in output
    assert "caller_function: controller" in output
    assert f"location: {tmp_path}/app.py:9" in output
    native.assert_called_once_with(tmp_path, "callers", {"symbol": "target", "file": "app.py", "limit": 3})


def test_error_guidance_and_version_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    """Report native failure verbatim and handle unsupported operations locally."""
    message = "Native MCP error: update required for pinned index version."
    native = Mock(return_value=(1, message))
    monkeypatch.setattr(read_code_native, "query", native)
    assert read_code_native.run("analyze", ["calls", "controller"], tmp_path) == 1
    assert capsys.readouterr().err.strip() == message
    assert read_code_native.run("analyze", ["dead-code"], tmp_path) == 1
    assert "Unsupported CodeGraph analyze command" in capsys.readouterr().err
    native.assert_called_once()


def test_missing_binary_reports_direct_read_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Read-only fallback guidance works when no native executable exists."""
    monkeypatch.setattr(read_code_native, "_ROOT", tmp_path)
    monkeypatch.setattr(read_code_native.shutil, "which", lambda name: None)
    status, output = read_code_native.query(tmp_path, "status", {})
    assert status == 1
    assert "CodeGraph unavailable" in output
    assert "read_code.py window" in output
