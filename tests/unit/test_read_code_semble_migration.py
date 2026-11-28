"""Unit tests verifying read_code.py drops legacy vector/reranker and uses Semble."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from scripts import read_code

REPO_ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_LEGACY_TOKENS = (
    "src.mcp_codebase.index",
    "mcp_codebase.index",
    "reranker_runtime",
    "reranker_daemon",
    "reranker_stdio_worker",
)


def test_read_code_contains_zero_legacy_vector_or_reranker_imports() -> None:
    """read_code.py must not reference legacy vector/reranker modules."""
    text = (REPO_ROOT / "scripts" / "read_code.py").read_text(encoding="utf-8")
    for token in FORBIDDEN_LEGACY_TOKENS:
        assert token not in text, f"scripts/read_code.py still references legacy token {token!r}"


def test_read_code_context_routes_through_semble_cli_fallback(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    """read_code.py context must delegate semantic search to Semble without any vector DB."""
    sample = tmp_path / "demo.py"
    sample.write_text('"""Demo."""\n\ndef target_fn() -> int:\n    """Return 1."""\n    return 1\n', encoding="utf-8")

    fake_payload = {
        "query": "target function",
        "results": [
            {
                "file_path": str(sample),
                "start_line": 3,
                "end_line": 5,
                "score": 0.91,
                "content": 'def target_fn() -> int:\n    """Return 1."""\n    return 1',
            }
        ],
    }
    invoked: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        """Capture Semble CLI invocation and return a synthetic Semble JSON payload."""
        invoked.append(list(cmd))
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps(fake_payload),
            stderr="",
        )

    monkeypatch.setattr(read_code.subprocess, "run", fake_run)
    rc = read_code.read_code_context(["target function"])
    assert rc == 0
    assert invoked, "expected Semble CLI to be invoked"
    assert any("semble" in str(part) for part in invoked[0])
    out = capsys.readouterr().out
    assert "demo.py" in out
    assert "target_fn" in out


def test_read_code_window_remains_direct_disk_read(tmp_path: Path, capsys) -> None:
    """Bounded read_code.py window reads must continue working directly from disk."""
    target = tmp_path / "sample.py"
    target.write_text("alpha = 1\nbeta = 2\n", encoding="utf-8")

    assert read_code.read_code_window([str(target), "1", "2"]) == 0
    out = capsys.readouterr().out
    assert "alpha = 1" in out
    assert "beta = 2" in out
