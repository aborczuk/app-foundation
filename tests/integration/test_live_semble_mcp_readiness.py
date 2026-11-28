"""Live-backend integration tests verifying fresh-session Semble MCP readiness and 5-query reuse."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts import semble_mcp_readiness as readiness

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_live_semble_mcp_registers_tools_and_completes_five_queries_on_single_process() -> None:
    """Fresh Semble MCP session must register search/find_related and run 5 searches on one process."""
    result = readiness.check_semble_mcp_readiness(
        config_path=REPO_ROOT / ".codex" / "config.toml",
        repo_root=REPO_ROOT,
        queries=readiness.DEFAULT_QUERIES,
        timeout_seconds=90.0,
    )
    assert result.ok is True, f"Semble MCP readiness failed [{result.category}]: {result.detail}"
    assert result.category is None
    assert "search" in result.registered_tools
    assert "find_related" in result.registered_tools
    assert result.queries_completed == 5
    assert result.process_starts == 1
    assert isinstance(result.pid, int) and result.pid > 0


def test_live_semble_mcp_readiness_cli_json_reports_ready() -> None:
    """Fresh subprocess CLI invocation of semble_mcp_readiness.py --queries 5 --json must pass."""
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "semble_mcp_readiness.py"), "--queries", "5", "--json"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr or proc.stdout
    payload = json.loads(proc.stdout.strip().splitlines()[-1])
    assert payload["ok"] is True
    assert payload["category"] is None
    assert payload["queries_completed"] == 5
    assert payload["process_starts"] == 1
    assert "search" in payload["registered_tools"]
    assert "find_related" in payload["registered_tools"]
