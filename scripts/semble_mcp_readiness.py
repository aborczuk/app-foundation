#!/usr/bin/env python3
"""Categorized Semble MCP readiness probe over standard MCP stdio JSON-RPC."""

from __future__ import annotations

import argparse
import json
import os
import select
import shutil
import subprocess
import sys
import time
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_TOOLS: tuple[str, ...] = ("search", "find_related")
DEFAULT_QUERIES: tuple[str, ...] = (
    "pipeline driver",
    "workflow evidence",
    "task ledger",
    "bootstrap session",
    "pretool dispatch",
)


@dataclass(frozen=True)
class ReadinessResult:
    """Structured Semble MCP readiness outcome with explicit failure category."""

    ok: bool
    category: str | None
    detail: str
    registered_tools: list[str] = field(default_factory=list)
    queries_completed: int = 0
    process_starts: int = 0
    pid: int | None = None


def _fail(category: str, detail: str, *, process_starts: int = 0, pid: int | None = None) -> ReadinessResult:
    """Build a failed ReadinessResult for one explicit failure category."""
    return ReadinessResult(
        ok=False,
        category=category,
        detail=detail.strip(),
        process_starts=process_starts,
        pid=pid,
    )


def _load_semble_config(config_path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Load and validate the [mcp_servers.semble] table from a Codex TOML config."""
    if not config_path.is_file():
        return None, f"config file not found: {config_path}"
    try:
        parsed = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return None, f"invalid TOML config {config_path}: {exc}"
    servers = parsed.get("mcp_servers")
    if not isinstance(servers, dict) or not isinstance(servers.get("semble"), dict):
        return None, f"missing [mcp_servers.semble] entry in {config_path}"
    semble = servers["semble"]
    command = semble.get("command")
    if not isinstance(command, str) or not command.strip():
        return None, "missing [mcp_servers.semble].command"
    return semble, None


def _resolve_executable(command: str) -> str | None:
    """Resolve an executable path or binary name on PATH."""
    candidate = Path(command)
    if candidate.is_absolute() or os.sep in command:
        return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else None
    return shutil.which(command)


def _rebase_repo_local_path(raw_path: str, repo_root: Path) -> str:
    """Rebase configured repo-local absolute paths onto the active checkout."""
    candidate = Path(raw_path)
    if not candidate.is_absolute() or candidate.exists():
        return raw_path
    for marker in (".venv", ".codegraphcontext"):
        if marker in candidate.parts:
            marker_index = candidate.parts.index(marker)
            return str(repo_root.joinpath(*candidate.parts[marker_index:]))
    if candidate.name == repo_root.name:
        return str(repo_root)
    return raw_path


def _send_jsonrpc(proc: subprocess.Popen[str], payload: dict[str, Any]) -> None:
    """Send one newline-delimited JSON-RPC message to the MCP server stdin."""
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(payload) + "\n")
    proc.stdin.flush()


def _read_jsonrpc_response(
    proc: subprocess.Popen[str],
    *,
    expected_id: int,
    timeout_seconds: float,
) -> tuple[dict[str, Any] | None, str | None]:
    """Read newline-delimited JSON-RPC frames until expected_id arrives or timeout/EOF."""
    assert proc.stdout is not None
    deadline = time.monotonic() + timeout_seconds
    fd = proc.stdout.fileno()
    while time.monotonic() < deadline:
        remaining = max(0.05, deadline - time.monotonic())
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready:
            continue
        line = proc.stdout.readline()
        if not line:
            return None, "MCP server closed stdout before responding"
        text = line.strip()
        if not text:
            continue
        try:
            msg = json.loads(text)
        except json.JSONDecodeError:
            continue
        if isinstance(msg, dict) and msg.get("id") == expected_id:
            return msg, None
    return None, f"timed out after {timeout_seconds:.1f}s waiting for JSON-RPC id={expected_id}"


def _read_stderr_excerpt(proc: subprocess.Popen[str]) -> str:
    """Collect a bounded stderr excerpt from a terminated or failing MCP server."""
    if proc.stderr is None:
        return ""
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                _, err = proc.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                _, err = proc.communicate(timeout=2)
        else:
            err = proc.stderr.read()
    except OSError:
        return ""
    lines = [line.strip() for line in (err or "").splitlines() if line.strip()]
    return " | ".join(lines[-8:])


def _terminate_process(proc: subprocess.Popen[str]) -> None:
    """Shut down a running MCP server subprocess cleanly."""
    if proc.poll() is not None:
        return
    try:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
    except OSError:
        pass
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)


def check_semble_mcp_readiness(
    *,
    config_path: Path | None = None,
    repo_root: Path | None = None,
    queries: Sequence[str] = (),
    timeout_seconds: float = 60.0,
) -> ReadinessResult:
    """Validate Semble MCP config, executable, cwd, startup, tool registration, and optional queries."""
    root = (repo_root or REPO_ROOT).resolve()
    cfg_path = config_path or (root / ".codex" / "config.toml")

    semble, cfg_error = _load_semble_config(cfg_path)
    if cfg_error or semble is None:
        return _fail("config", cfg_error or "invalid config")

    command = _rebase_repo_local_path(str(semble["command"]).strip(), root)
    resolved_exec = _resolve_executable(command)
    if not resolved_exec:
        return _fail("executable", f"executable not found on PATH: {command}")

    raw_cwd = semble.get("cwd")
    cwd = Path(_rebase_repo_local_path(str(raw_cwd), root)) if raw_cwd else root
    if not cwd.is_dir():
        return _fail("cwd", f"working directory does not exist: {cwd}")

    raw_args = semble.get("args", [])
    args = [str(item) for item in raw_args] if isinstance(raw_args, list) else []
    env = os.environ.copy()
    raw_env = semble.get("env")
    if isinstance(raw_env, dict):
        for key, value in raw_env.items():
            env[str(key)] = _rebase_repo_local_path(str(value), root)

    try:
        proc = subprocess.Popen(
            [resolved_exec, *args],
            cwd=str(cwd),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except OSError as exc:
        return _fail("process_start", f"failed to spawn Semble MCP: {exc}")

    pid = proc.pid
    try:
        _send_jsonrpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "semble-readiness-probe", "version": "1.0.0"},
                },
            },
        )
        init_resp, init_err = _read_jsonrpc_response(proc, expected_id=1, timeout_seconds=timeout_seconds)
        if init_err or init_resp is None or "error" in init_resp:
            stderr_text = _read_stderr_excerpt(proc)
            detail = init_err or json.dumps(init_resp.get("error") if init_resp else {})
            if stderr_text:
                detail = f"{detail} | stderr: {stderr_text}"
            return _fail("process_start", detail, process_starts=1, pid=pid)

        _send_jsonrpc(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        _send_jsonrpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools_resp, tools_err = _read_jsonrpc_response(proc, expected_id=2, timeout_seconds=timeout_seconds)
        if tools_err or tools_resp is None or "error" in tools_resp:
            return _fail(
                "tool_registration",
                tools_err or f"tools/list failed: {tools_resp}",
                process_starts=1,
                pid=pid,
            )

        raw_tools = (tools_resp.get("result") or {}).get("tools") or []
        names = sorted(str(tool.get("name", "")) for tool in raw_tools if isinstance(tool, dict) and tool.get("name"))
        missing = [req for req in REQUIRED_TOOLS if req not in names]
        if missing:
            return _fail(
                "tool_registration",
                f"missing required Semble MCP tool(s): {', '.join(missing)} (found: {', '.join(names) or 'none'})",
                process_starts=1,
                pid=pid,
            )

        completed = 0
        for offset, query in enumerate(queries, start=3):
            _send_jsonrpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": offset,
                    "method": "tools/call",
                    "params": {
                        "name": "search",
                        "arguments": {"query": query, "repo": str(cwd), "top_k": 3, "max_snippet_lines": 5},
                    },
                },
            )
            call_resp, call_err = _read_jsonrpc_response(proc, expected_id=offset, timeout_seconds=timeout_seconds)
            if call_err or call_resp is None or "error" in call_resp or (call_resp.get("result") or {}).get("isError"):
                return _fail(
                    "tool_registration",
                    call_err or f"search tool call failed for query {query!r}: {call_resp}",
                    process_starts=1,
                    pid=pid,
                )
            completed += 1

        return ReadinessResult(
            ok=True,
            category=None,
            detail="Semble MCP ready",
            registered_tools=names,
            queries_completed=completed,
            process_starts=1,
            pid=pid,
        )
    finally:
        _terminate_process(proc)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for categorized Semble MCP readiness verification."""
    parser = argparse.ArgumentParser(description="Verify Semble MCP startup, tool registration, and query reuse.")
    parser.add_argument("--config", type=Path, default=None, help="Path to Codex TOML config.")
    parser.add_argument("--queries", type=int, default=0, help="Number of sequential search queries to run (0-5).")
    parser.add_argument("--timeout", type=float, default=60.0, help="Per-request timeout in seconds.")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    args = parser.parse_args(argv)

    query_list = list(DEFAULT_QUERIES[: max(0, args.queries)])
    result = check_semble_mcp_readiness(
        config_path=args.config,
        queries=query_list,
        timeout_seconds=args.timeout,
    )
    if args.json:
        print(json.dumps(asdict(result), sort_keys=True))
    elif result.ok:
        print(
            f"OK: Semble MCP ready (pid={result.pid}, tools={','.join(result.registered_tools)}, "
            f"queries={result.queries_completed}, starts={result.process_starts})"
        )
    else:
        print(f"ERROR [{result.category}]: {result.detail}", file=sys.stderr)
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
