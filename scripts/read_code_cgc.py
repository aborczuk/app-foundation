"""CodeGraphContext adapters for the bounded ``read_code`` CLI."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

FIND_COMMANDS = frozenset({"name", "pattern", "type", "variable", "content", "decorator", "argument"})
ANALYZE_COMMANDS = frozenset(
    {"callers", "calls", "chain", "deps", "tree", "impact", "complexity", "dead-code", "overrides", "variable"}
)


@dataclass(frozen=True)
class StructuralArgs:
    """Parsed structural query arguments and shortlist controls."""

    command: str
    forwarded_args: list[str]
    show_shortlist: bool
    candidate_index: int


@dataclass(frozen=True)
class FindMatch:
    """One repo-local row returned by ``cgc find``."""

    name: str
    match_type: str
    location: str


@dataclass(frozen=True)
class AnalyzeMatch:
    """One repo-local row returned by ``cgc analyze``."""

    columns: dict[str, str]
    location: str


def parse_args(argv: list[str], *, allowed: frozenset[str], mode: str) -> StructuralArgs | None:
    """Parse a CGC query without forwarding shortlist-only flags."""
    if not argv or argv[0] not in allowed:
        print(f"ERROR: unsupported {mode} subcommand", file=sys.stderr)
        return None
    forwarded: list[str] = []
    show_shortlist = False
    candidate_index = 0
    index = 1
    while index < len(argv):
        token = argv[index]
        if token == "--show-shortlist":
            show_shortlist = True
        elif token == "--next-candidate":
            candidate_index += 1
        elif token == "--candidate-index" and index + 1 < len(argv):
            index += 1
            try:
                candidate_index = int(argv[index])
            except ValueError:
                print("ERROR: --candidate-index requires an integer", file=sys.stderr)
                return None
        else:
            forwarded.append(token)
        index += 1
    return StructuralArgs(argv[0], forwarded, show_shortlist, candidate_index)


def _table_rows(raw_output: str) -> tuple[list[str], list[list[str]]]:
    """Parse the first Rich-style table from CGC output."""
    rows: list[list[str]] = []
    for line in raw_output.splitlines():
        if "│" not in line:
            continue
        cells = [cell.strip() for cell in line.strip().strip("│").split("│")]
        if cells and all(cells):
            rows.append(cells)
    return (rows[0], rows[1:]) if rows else ([], [])


def _repo_local_location(location: str, repo_root: Path) -> bool:
    """Return whether a CGC location resolves inside the repository."""
    raw_path = location.rsplit(":", 1)[0]
    try:
        return Path(raw_path).resolve().is_relative_to(repo_root.resolve())
    except (OSError, ValueError):
        return False


def parse_find_output(raw_output: str, repo_root: Path) -> list[FindMatch]:
    """Extract repo-local matches from a ``cgc find`` table."""
    headers, rows = _table_rows(raw_output)
    if "Location" not in headers:
        return []
    result: list[FindMatch] = []
    for row in rows:
        if len(row) != len(headers):
            continue
        columns = dict(zip(headers, row, strict=True))
        location = columns["Location"]
        if _repo_local_location(location, repo_root):
            result.append(FindMatch(columns.get("Name", ""), columns.get("Type", ""), location))
    return result


def parse_analyze_output(raw_output: str, repo_root: Path) -> list[AnalyzeMatch]:
    """Extract repo-local matches from a ``cgc analyze`` table."""
    headers, rows = _table_rows(raw_output)
    if "Location" not in headers:
        return []
    result: list[AnalyzeMatch] = []
    for row in rows:
        if len(row) != len(headers):
            continue
        columns = dict(zip(headers, row, strict=True))
        location = columns["Location"]
        if _repo_local_location(location, repo_root):
            result.append(AnalyzeMatch(columns, location))
    return result


def init_env(repo_root: Path) -> None:
    """Initialize repository-local CodeGraphContext environment defaults."""
    os.environ.setdefault("CODEGRAPH_DATA_DIR", str(repo_root / ".codegraphcontext"))


def _cgc_env(repo_root: Path) -> dict[str, str]:
    """Return the repository-isolated tool environment for CGC."""
    from workflow_evidence import repo_local_tool_env

    return repo_local_tool_env(repo_root)


def _ensure_fresh(repo_root: Path) -> bool:
    """Enforce Feature 060 freshness before authoritative structural reads."""
    from read_code_health import ensure_codegraph_fresh_for_read

    return ensure_codegraph_fresh_for_read(repo_root)


def _run(mode: str, parsed: StructuralArgs, repo_root: Path) -> subprocess.CompletedProcess[str]:
    """Run one CGC query with deterministic repository-local state."""
    init_env(repo_root)
    return subprocess.run(
        ["uv", "run", "--no-sync", "cgc", mode, parsed.command, *parsed.forwarded_args],
        cwd=str(repo_root),
        env=_cgc_env(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )


def run_find(argv: list[str], repo_root: Path) -> int:
    """Run a freshness-guarded CodeGraphContext ``find`` query."""
    parsed = parse_args(argv, allowed=FIND_COMMANDS, mode="find")
    if parsed is None or not parsed.forwarded_args or not _ensure_fresh(repo_root):
        return 1
    proc = _run("find", parsed, repo_root)
    raw = proc.stdout or proc.stderr
    if proc.returncode != 0:
        print(raw, file=sys.stderr)
        return proc.returncode
    matches = parse_find_output(raw, repo_root)
    if not matches:
        print(raw)
        return 0
    if parsed.candidate_index < 0 or parsed.candidate_index >= len(matches):
        print(f"ERROR: candidate index {parsed.candidate_index} is outside 0..{len(matches) - 1}", file=sys.stderr)
        return 1
    selected = matches[parsed.candidate_index]
    print(f"name: {selected.name}")
    print(f"type: {selected.match_type}")
    print(f"location: {selected.location}")
    print(f"match_index: {parsed.candidate_index}/{len(matches) - 1}")
    if parsed.candidate_index + 1 < len(matches):
        print("hint: use --next-candidate for the next ranked match")
    if parsed.show_shortlist:
        for match in matches:
            print(f"shortlist: {match.name} {match.location}")
    return 0


def run_analyze(argv: list[str], repo_root: Path) -> int:
    """Run a freshness-guarded CodeGraphContext ``analyze`` query."""
    parsed = parse_args(argv, allowed=ANALYZE_COMMANDS, mode="analyze")
    if parsed is None or not _ensure_fresh(repo_root):
        return 1
    proc = _run("analyze", parsed, repo_root)
    raw = proc.stdout or proc.stderr
    if proc.returncode != 0:
        print(raw, file=sys.stderr)
        return proc.returncode
    matches = parse_analyze_output(raw, repo_root)
    if not matches:
        print(raw)
        return 0
    if parsed.candidate_index < 0 or parsed.candidate_index >= len(matches):
        print(f"ERROR: candidate index {parsed.candidate_index} is outside 0..{len(matches) - 1}", file=sys.stderr)
        return 1
    selected = matches[parsed.candidate_index]
    print(f"analyze_command: {parsed.command}")
    for name, value in selected.columns.items():
        print(f"{name.casefold().replace(' ', '_')}: {value}")
    print(f"match_index: {parsed.candidate_index}/{len(matches) - 1}")
    if parsed.show_shortlist:
        for match in matches:
            print(f"shortlist: {match.location}")
    return 0
