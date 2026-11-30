"""Adapt observable Codex tool calls without retaining arguments, results, or commands."""

import re
import shlex
from pathlib import Path
from typing import Any, Literal

from benchmark_execution.codex_events import CODEX_EVENT_SOURCE, iter_event_objects
from benchmark_execution.models import BenchmarkEvent, TaskRunIdentity

_MCP_COMPONENTS = ("semble", "codegraph", "codebase-lsp")
_TOOL_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,79}")
_READ_CODE_MODES = {"analyze", "context", "find", "headings", "window"}


def _read_code_mode(command: str) -> str | None:
    """Recognize the standard read-code CLI forms in a single shell command."""
    try:
        argv = shlex.split(command)
        if len(argv) == 3 and argv[0] in ("/bin/bash", "/bin/sh", "/bin/zsh") and argv[1] in ("-c", "-lc"):
            command = argv[2]
        if "\n" in command:
            return None
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        argv = list(lexer)
    except ValueError:
        return None
    if any(re.fullmatch(r"[();<>|&]+", arg) for arg in argv):
        return None
    if argv[:2] == ["uv", "run"]:
        argv = argv[2:]
        if argv[:1] == ["--no-sync"]:
            argv = argv[1:]
    if len(argv) >= 3 and argv[0] in ("python", "python3") and argv[1] == "scripts/read_code.py":
        if argv[2] in _READ_CODE_MODES:
            return argv[2]
    return None


def _tool_metadata(item: dict[str, Any]) -> tuple[str, str] | None:
    """Select known MCP identifiers or a bounded shell command classification."""
    item_type = item.get("type")
    if item_type == "mcp_tool_call":
        server, tool = item.get("server"), item.get("tool")
        if server in _MCP_COMPONENTS and isinstance(tool, str) and _TOOL_NAME.fullmatch(tool):
            return server, tool
    if item_type == "command_execution":
        command = item.get("command")
        mode = _read_code_mode(command) if isinstance(command, str) else None
        return ("read-code", mode) if mode else ("shell", "command_execution")
    return None


def _status(value: object) -> Literal["completed", "failed", "unknown"]:
    """Keep only Codex's observed terminal statuses."""
    if value == "completed":
        return "completed"
    if value == "failed":
        return "failed"
    return "unknown"


def collect_tool_events(artifact: Path, identity: TaskRunIdentity) -> tuple[BenchmarkEvent, ...]:
    """Correlate completed items in the attempt's Codex transcript to the task trace."""
    observations: dict[str, BenchmarkEvent] = {}
    for event in iter_event_objects(artifact):
        item = event.get("item")
        if event.get("type") != "item.completed" or not isinstance(item, dict):
            continue
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id or item_id in observations:
            continue
        metadata = _tool_metadata(item)
        if metadata:
            component, name = metadata
            observations[item_id] = BenchmarkEvent(
                kind="tool", component=component, name=name, status=_status(item.get("status")),
                source=CODEX_EVENT_SOURCE, trace_id=identity.trace_id,
            )
    return tuple(observations.values())
