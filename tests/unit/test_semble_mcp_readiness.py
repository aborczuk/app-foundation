"""Unit tests for Semble MCP configuration and categorized readiness diagnostics."""

from __future__ import annotations

import importlib
import sys
import tomllib
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_readiness() -> Any:
    """Import scripts.semble_mcp_readiness for contract assertions."""
    return importlib.import_module("scripts.semble_mcp_readiness")


def _write_config(tmp_path: Path, body: str) -> Path:
    """Write a temporary Codex TOML config file and return its path."""
    cfg = tmp_path / ".codex" / "config.toml"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(body, encoding="utf-8")
    return cfg


def test_codex_config_pins_semble_no_sync_cache_and_auto_approval() -> None:
    """Repo .codex/config.toml must configure Semble with absolute venv binary, repo cache, and auto approval."""
    config = tomllib.loads((REPO_ROOT / ".codex" / "config.toml").read_text(encoding="utf-8"))
    semble = config["mcp_servers"]["semble"]

    assert Path(semble["command"]).parts[-3:] == (".venv", "bin", "semble")
    assert semble["args"] == ["--content", "all"]
    assert Path(semble["cwd"]).name == REPO_ROOT.name
    assert Path(semble["env"]["SEMBLE_CACHE_LOCATION"]).parts[-2:] == (".codegraphcontext", "semble-cache")
    assert semble["default_tools_approval_mode"] == "approve"
    assert semble["tools"]["search"]["approval_mode"] == "approve"
    assert semble["tools"]["find_related"]["approval_mode"] == "approve"


def test_readiness_categorizes_config_failure(tmp_path: Path) -> None:
    """Missing config file or missing [mcp_servers.semble] must report category='config'."""
    mod = _load_readiness()

    missing = mod.check_semble_mcp_readiness(config_path=tmp_path / "missing.toml", repo_root=tmp_path)
    assert missing.ok is False
    assert missing.category == "config"

    empty_cfg = _write_config(tmp_path, "[mcp_servers]\n")
    no_semble = mod.check_semble_mcp_readiness(config_path=empty_cfg, repo_root=tmp_path)
    assert no_semble.ok is False
    assert no_semble.category == "config"


def test_readiness_categorizes_executable_failure(tmp_path: Path) -> None:
    """An unresolvable command executable must report category='executable'."""
    mod = _load_readiness()
    cfg = _write_config(
        tmp_path,
        f"""
[mcp_servers.semble]
command = "nonexistent-semble-binary-xyz"
args = ["run", "--no-sync", "semble"]
cwd = "{tmp_path}"
""",
    )

    result = mod.check_semble_mcp_readiness(config_path=cfg, repo_root=tmp_path)
    assert result.ok is False
    assert result.category == "executable"


def test_readiness_categorizes_cwd_failure(tmp_path: Path) -> None:
    """A nonexistent working directory must report category='cwd'."""
    mod = _load_readiness()
    missing_dir = tmp_path / "does-not-exist"
    cfg = _write_config(
        tmp_path,
        f"""
[mcp_servers.semble]
command = "{sys.executable}"
args = ["-c", "pass"]
cwd = "{missing_dir}"
""",
    )

    result = mod.check_semble_mcp_readiness(config_path=cfg, repo_root=tmp_path)
    assert result.ok is False
    assert result.category == "cwd"


def test_readiness_categorizes_process_start_failure(tmp_path: Path) -> None:
    """A process that exits before MCP initialize must report category='process_start' with stderr."""
    mod = _load_readiness()
    cfg = _write_config(
        tmp_path,
        f"""
[mcp_servers.semble]
command = "{sys.executable}"
args = ["-c", "import sys; sys.stderr.write('boom startup\\n'); sys.exit(2)"]
cwd = "{tmp_path}"
""",
    )

    result = mod.check_semble_mcp_readiness(config_path=cfg, repo_root=tmp_path, timeout_seconds=5)
    assert result.ok is False
    assert result.category == "process_start"
    assert "boom startup" in result.detail


def test_readiness_categorizes_tool_registration_failure(tmp_path: Path) -> None:
    """An MCP server missing search or find_related in tools/list must report category='tool_registration'."""
    mod = _load_readiness()
    fake_server = tmp_path / "fake_missing_tools.py"
    fake_server.write_text(
        """
import json, sys
for line in sys.stdin:
    req = json.loads(line)
    method = req.get("method")
    if method == "initialize":
        resp = {"jsonrpc": "2.0", "id": req["id"], "result": {"protocolVersion": "2024-11-05", "capabilities": {}}}
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
    elif method == "tools/list":
        resp = {"jsonrpc": "2.0", "id": req["id"], "result": {"tools": [{"name": "other_tool"}]}}
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
""",
        encoding="utf-8",
    )
    cfg = _write_config(
        tmp_path,
        f"""
[mcp_servers.semble]
command = "{sys.executable}"
args = ["{fake_server}"]
cwd = "{tmp_path}"
""",
    )

    result = mod.check_semble_mcp_readiness(config_path=cfg, repo_root=tmp_path, timeout_seconds=5)
    assert result.ok is False
    assert result.category == "tool_registration"
    assert "search" in result.detail


def test_readiness_succeeds_and_reuses_single_process_for_five_queries(tmp_path: Path) -> None:
    """A healthy Semble MCP server must complete 5 sequential searches reusing one process."""
    mod = _load_readiness()
    fake_server = tmp_path / "fake_semble_mcp.py"
    fake_server.write_text(
        """
import json, os, sys
pid = os.getpid()
for line in sys.stdin:
    req = json.loads(line)
    method = req.get("method")
    if method == "initialize":
        resp = {"jsonrpc": "2.0", "id": req["id"], "result": {"protocolVersion": "2024-11-05", "capabilities": {}}}
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
    elif method == "tools/list":
        resp = {
            "jsonrpc": "2.0",
            "id": req["id"],
            "result": {"tools": [{"name": "search"}, {"name": "find_related"}]},
        }
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
    elif method == "tools/call":
        resp = {
            "jsonrpc": "2.0",
            "id": req["id"],
            "result": {"content": [{"type": "text", "text": f"pid={pid}"}], "isError": False},
        }
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
""",
        encoding="utf-8",
    )
    cfg = _write_config(
        tmp_path,
        f"""
[mcp_servers.semble]
command = "{sys.executable}"
args = ["{fake_server}"]
cwd = "{tmp_path}"

[mcp_servers.semble.tools.search]
approval_mode = "auto"

[mcp_servers.semble.tools.find_related]
approval_mode = "auto"
""",
    )

    result = mod.check_semble_mcp_readiness(
        config_path=cfg,
        repo_root=tmp_path,
        queries=["q1", "q2", "q3", "q4", "q5"],
        timeout_seconds=5,
    )
    assert result.ok is True
    assert result.category is None
    assert result.registered_tools == ["find_related", "search"]
    assert result.queries_completed == 5
    assert result.process_starts == 1
