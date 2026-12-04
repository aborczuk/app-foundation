"""Group benchmark tool errors with links to the original local artifacts."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from benchmark_execution.codex_events import iter_numbered_event_objects

FAILURE_SUMMARY_FILE = "tool-failures.json"
_DENIAL = "Command blocked by PreToolUse hook:"
_PYTEST_USAGE = "Pytest exited with a command-line or configuration error"
_SHELL_TOOLS = {
    "pytest_guard.py": "Pytest guard", "git_diff_guard.py": "Diff guard",
    "read_code.py": "Bounded reader", "pytest": "Pytest", "unittest": "Unittest",
}


@dataclass
class FailureGroup:
    """Count one error category and point to its first diagnostic."""

    tool: str
    reason: str
    count: int
    path: str
    line: int


def _shell_reason(tool: str, output: str, exit_code: int) -> str:
    """Classify common environmental and usage errors without copying log text."""
    output = output.lower()
    if "no such file or directory" in output and ("ls:" in output or "cannot access" in output):
        return "The requested file or helper path does not exist in this working directory"
    if "can't open file" in output and "no such file" in output:
        return "The helper script was unavailable at the requested path"
    if tool == "Diff guard" and any(message in output for message in (
        "not a git repository", "could not access", "path is outside repo root",
    )):
        return "The diff could not resolve the target checkout or path"
    if "target python is not executable" in output:
        return "Target Python was missing or not executable"
    if "unrecognized arguments" in output and "--reruns" in output:
        return "Pytest rejected --reruns"
    if tool in ("Pytest guard", "Pytest") and exit_code == 4:
        return _PYTEST_USAGE
    if "unsupported read_code mode" in output or "unrecognized arguments:" in output:
        return "The command used an unsupported argument"
    if "modulenotfounderror" in output or "importerror" in output:
        return "Python could not import a module"
    exception = re.search(r"(?m)^([a-z_][a-z0-9_]*(?:error|exception)):\s*(.+)$", output)
    if exception:
        return f"{exception[1]}: {exception[2][:180]}"
    return f"Command exited with status {exit_code}"


def _command_failures(artifact: Path) -> Iterator[tuple[str, str, int]]:
    """Collect failed executions and attach pytest diagnostics read on the next call."""
    pending_usage: int | None = None
    for line, event in iter_numbered_event_objects(artifact):
        item = event.get("item", {})
        if event.get("type") != "item.completed" or not isinstance(item, dict):
            continue
        if item.get("type") == "mcp_tool_call" and item.get("status") == "failed":
            server = item.get("server")
            tool = server if server in ("semble", "codegraph", "codebase-lsp") else "MCP"
            yield tool, "MCP tool returned an error", line
        if item.get("type") != "command_execution":
            continue
        command = str(item.get("command", ""))
        output = str(item.get("aggregated_output", ""))
        match = re.search(r"\b(?:pytest_guard\.py|git_diff_guard\.py|read_code\.py|pytest|unittest)\b", command)
        tool = _SHELL_TOOLS[match[0]] if match else "Shell"
        if tool == "Pytest guard" and pending_usage is not None:
            if re.search(r"pytest_guard\.py\s+show\s+.*--latest\b", command) and "unrecognized arguments" in output:
                yield tool, _shell_reason(tool, output, 4), line
            else:
                yield tool, _PYTEST_USAGE, pending_usage
            pending_usage = None
        exit_code = item.get("exit_code")
        if type(exit_code) is not int or exit_code == 0 or _DENIAL in output:
            continue
        reason = _shell_reason(tool, output, exit_code)
        if tool == "Pytest guard" and reason == _PYTEST_USAGE:
            pending_usage = line
        else:
            yield tool, reason, line
    if pending_usage is not None:
        yield "Pytest guard", _PYTEST_USAGE, pending_usage


def _denial_reason(output: str) -> str:
    """Label one denial without publishing its command or raw hook output."""
    reason = output.split(_DENIAL, 1)[1].partition(". Command:")[0]
    for marker, label in (
        ("Direct grep/rg", "Hook required Semble for repo search"),
        ("windows over", "Hook rejected an oversized source window"),
        ("Direct git diff", "Hook required the bounded diff wrapper"),
        ("Direct pytest", "Hook required the pytest wrapper"),
    ):
        if marker in reason:
            return label
    return "Hook denied a tool action"


def _hook_failures(artifact: Path) -> Iterator[tuple[str, str, int]]:
    """Read hook denials from tool outputs retained in the session log."""
    for line, event in iter_numbered_event_objects(artifact):
        payload = event.get("payload", {})
        if event.get("type") != "response_item" or not isinstance(payload, dict) or payload.get("type") not in (
            "custom_tool_call_output", "function_call_output",
        ):
            continue
        output = payload.get("output", "")
        contents = output if isinstance(output, list) else [output]
        for content in contents:
            value = content.get("text", "") if isinstance(content, dict) else content
            if isinstance(value, str) and re.search(rf"(?m)^\s*{re.escape(_DENIAL)}", value):
                yield "PreToolUse", _denial_reason(value), line
                break


def _setup_failures(artifact: Path) -> Iterator[tuple[str, str, int]]:
    """Report named setup failures even when Codex never started."""
    checks = {
        "Semble cold cached MCP search",
        "CodeGraph cold indexed MCP search",
        "target git diff redirect",
        "target pytest redirect and collection",
        "preflight process",
    }
    for line, event in iter_numbered_event_objects(artifact):
        check = event.get("check")
        if event.get("status") == "failed" and isinstance(check, str) and check in checks:
            yield "Preflight", check, line


def collect_failures(directory: Path) -> list[FailureGroup]:
    """Summarize retained local evidence for a single profile and task."""
    groups: dict[tuple[str, str], FailureGroup] = {}
    for pattern, collect in (
        ("codex.txt", _command_failures),
        ("sessions/**/rollout-*.jsonl", _hook_failures),
        ("foundation-preflight.jsonl", _setup_failures),
    ):
        for artifact in sorted(directory.glob(f"harbor/trial/*/agent/{pattern}")):
            relative = artifact.relative_to(directory).as_posix()
            for tool, reason, line in collect(artifact):
                key = tool, reason
                if key not in groups:
                    groups[key] = FailureGroup(tool, reason, 0, relative, line)
                groups[key].count += 1
    return sorted(groups.values(), key=lambda group: (-group.count, group.tool, group.reason))
