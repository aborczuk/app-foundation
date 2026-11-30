"""Run bounded structural queries through the pinned native CodeGraph MCP server."""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import shutil
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_VERSION = "1.6.6"
_TOOLS = "explore,search,callers,callees,impact,status"
_COMMANDS = {
    "find": {"name": "search", "pattern": "search", "variable": "search"},
    "analyze": {"callers": "callers", "calls": "callees", "impact": "impact"},
}
_SEARCH_ROW = re.compile(
    r"^\*\*(?P<name>.+?)\*\* \((?P<kind>[\w-]+)\)\n(?P<location>[^\n]+)(?:\n`[^\n]+`)?$",
    re.MULTILINE,
)
_CALL_ROW = re.compile(r"^- (?P<name>.+?) \((?P<kind>[\w-]+)\) - (?P<location>[^\n]+)$", re.MULTILINE)


async def _query(root: Path, binary: str, tool: str, arguments: dict[str, str | int]) -> tuple[int, str]:
    """Open native stdio through the upstream proxy and make one bounded call."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.types import TextContent

    server = StdioServerParameters(
        command=binary,
        args=["serve", "--mcp", "--no-telemetry", "--path", str(root)],
        cwd=root,
        env={**os.environ, "CODEGRAPH_MCP_TOOLS": _TOOLS},
    )
    async with asyncio.timeout(20), stdio_client(server) as (reader, writer), ClientSession(reader, writer) as client:
        identity = (await client.initialize()).serverInfo
        if identity.name != "codegraph" or identity.version != _VERSION:
            return 1, f"Expected CodeGraph {_VERSION}; MCP reported {identity.name} {identity.version}."
        response = await client.call_tool(f"codegraph_{tool}", arguments)
        output = "\n".join(block.text for block in response.content if isinstance(block, TextContent))
        return int(bool(response.isError) or not output), output or "Native CodeGraph returned no text."


def query(root: Path, tool: str, arguments: dict[str, str | int]) -> tuple[int, str]:
    """Return upstream text or an unavailable message with a direct-read fallback."""
    local = _ROOT / "node_modules/.bin/codegraph"
    binary = str(local) if local.is_file() else shutil.which("codegraph")
    if binary is None:
        return 1, "CodeGraph unavailable. Run npm ci or use read_code.py window for current source."
    try:
        return asyncio.run(_query(root, binary, tool, arguments))
    except Exception as error:
        detail: BaseException = error
        while isinstance(detail, BaseExceptionGroup):
            detail = detail.exceptions[0]
        return 1, f"CodeGraph unavailable ({type(detail).__name__}). Use read_code.py window for current source."


def write_result(result: tuple[int, str]) -> int:
    """Keep native diagnostic text intact and use stderr on failure."""
    status, text = result
    print(text, file=sys.stderr if status else sys.stdout)
    return status


def _location(root: Path, raw: str) -> str | None:
    """Return an absolute checkout-local location, retaining call-site annotations."""
    location, annotation, call_site = raw.partition(" — ")
    path, separator, suffix = location.partition(":")
    path = str((root / path).resolve())
    return f"{path}{separator}{suffix}{annotation}{call_site}" if Path(path).is_relative_to(root.resolve()) else None


def _render_matches(text: str, root: Path, options: argparse.Namespace, mode: str) -> int:
    """Keep the compact anchor format and preserve upstream notices outside the rows."""
    pattern = _SEARCH_ROW if mode == "find" else _CALL_ROW
    rows = list(pattern.finditer(text))
    if not rows:
        return write_result((0, text))
    matches = [
        (row, location) for row in rows
        if (location := _location(root, row["location"])) is not None
        and (options.command != "name" or options.query == row["name"])
    ]
    notices = pattern.sub("", text).strip()
    if notices:
        print(notices)
    if not matches:
        print("No matching CodeGraph locations in this checkout.")
        return 0
    index = options.candidate_index + options.next_candidate
    if not 0 <= index < len(matches):
        return write_result((1, f"ERROR: candidate index {index} is outside 0..{len(matches) - 1}"))
    selected, location = matches[index]
    if mode == "find":
        print(f"name: {selected['name']}\ntype: {selected['kind']}")
    else:
        field = "caller_function" if options.command == "callers" else "called_function"
        print(f"analyze_command: {options.command}\n{field}: {selected['name']}")
    print(f"location: {location}\nmatch_index: {index}/{len(matches) - 1}")
    if index + 1 < len(matches):
        print("hint: use --next-candidate for the next ranked match")
    if options.show_shortlist:
        for row, match_location in matches:
            print(f"shortlist: {row['name']} {match_location}" if mode == "find" else f"shortlist: {match_location}")
    return 0


def run(mode: str, argv: list[str], root: Path) -> int:
    """Route supported reader operations and reject commands without native equivalents."""
    commands = _COMMANDS[mode]
    if not argv or argv[0] not in commands:
        supported = ", ".join([*commands, "status"] if mode == "analyze" else commands)
        return write_result((
            1, f"Unsupported CodeGraph {mode} command. Supported: {supported}. Use Semble or read_code.py window.",
        ))
    tool = commands[argv[0]]
    parser = argparse.ArgumentParser(prog=f"read_code.py {mode}")
    parser.add_argument("command")
    parser.add_argument("query")
    if mode == "analyze":
        parser.add_argument("--file")
    if tool == "impact":
        parser.add_argument("--depth", type=int)
    else:
        parser.add_argument("--limit", type=int)
        parser.add_argument("--candidate-index", type=int, default=0)
        parser.add_argument("--next-candidate", action="count", default=0)
        parser.add_argument("--show-shortlist", action="store_true")
    try:
        options = parser.parse_args(argv)
    except SystemExit as error:
        return 0 if error.code == 0 else 1
    arguments: dict[str, str | int] = {"query" if tool == "search" else "symbol": options.query}
    for key in ("file", "limit", "depth"):
        if (value := getattr(options, key, None)) is not None:
            arguments[key] = value
    if options.command == "variable":
        arguments["kind"] = "variable"
    status, result = query(root, tool, arguments)
    if status or tool == "impact":
        return write_result((status, result))
    return _render_matches(result, root, options, mode)
