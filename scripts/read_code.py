#!/usr/bin/env python3
"""Bounded repository reader backed by Semble, CodeGraphContext, and disk."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    from scripts import read_code_cgc
except ModuleNotFoundError:  # pragma: no cover - direct script execution
    import read_code_cgc

REPO_ROOT = Path(__file__).resolve().parents[1]
READ_CODE_MAX_LINES = 80
SEMBLE_DEFAULT_TOP_K = 5
SEMBLE_DEFAULT_SNIPPET_LINES = 10
_MARKDOWN_SUFFIXES = frozenset({".md", ".markdown", ".mdx"})
_FIND_COMMANDS = frozenset({"name", "pattern", "type", "variable", "content", "decorator", "argument"})
_ANALYZE_COMMANDS = frozenset(
    {"callers", "calls", "chain", "deps", "tree", "impact", "complexity", "dead-code", "overrides", "variable"}
)


@dataclass(frozen=True)
class _ContextArgs:
    """Parsed arguments for Semble-backed semantic context lookups."""

    query: str
    path_filter: Path | None
    candidate_index: int
    inline_body: bool
    top_k: int
    max_snippet_lines: int


@dataclass(frozen=True)
class _WindowArgs:
    """Parsed and validated arguments for a bounded disk window."""

    file_path: Path
    start_line: int
    end_line: int
    pattern: str
    use_hud_fast_path: bool
    allow_fallback: bool


def _semble_executable() -> str:
    """Return the repo-local Semble CLI executable path when available."""
    venv_semble = REPO_ROOT / ".venv" / "bin" / "semble"
    if venv_semble.is_file():
        return str(venv_semble)
    return "semble"


def _semble_env() -> dict[str, str]:
    """Build deterministic environment for Semble CLI preserving HuggingFace model cache."""
    env = dict(os.environ)
    env["SEMBLE_CACHE_LOCATION"] = str(REPO_ROOT / ".codegraphcontext" / "semble-cache")
    env["UV_CACHE_DIR"] = str(REPO_ROOT / ".codegraphcontext" / ".uv-cache")
    env.setdefault("HF_HUB_OFFLINE", "1")
    return env


def _markdown_heading_lines(target_file: Path) -> list[tuple[int, str]]:
    """Collect markdown heading lines in file order."""
    headings: list[tuple[int, str]] = []
    heading_pattern = re.compile(r"^(#{1,6})\s+.+$")
    with target_file.open(encoding="utf-8") as handle:
        for index, line in enumerate(handle, start=1):
            stripped = line.rstrip("\n")
            if heading_pattern.match(stripped):
                headings.append((index, stripped))
    return headings


def _resolve_target_path(raw_path: str) -> Path:
    """Resolve a user-supplied file or directory path relative to REPO_ROOT."""
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        return (REPO_ROOT / candidate).resolve()
    return candidate.resolve()


def _parse_int_flag(argv: list[str], index: int, flag: str) -> tuple[int | None, int]:
    """Parse an integer flag value from argv or report an error."""
    if index + 1 >= len(argv):
        print(f"ERROR: {flag} requires an integer value", file=sys.stderr)
        return None, index + 1
    try:
        return int(argv[index + 1]), index + 2
    except ValueError:
        print(f"ERROR: {flag} requires an integer value", file=sys.stderr)
        return None, index + 2


def _parse_context_args(argv: list[str]) -> _ContextArgs | None:
    """Parse arguments for `read_code.py context`."""
    query_parts: list[str] = []
    path_filter: Path | None = None
    candidate_index = 0
    inline_body = False
    top_k = SEMBLE_DEFAULT_TOP_K
    max_snippet_lines = SEMBLE_DEFAULT_SNIPPET_LINES

    index = 0
    while index < len(argv):
        token = argv[index]
        if token in {"--path", "-p"}:
            if index + 1 >= len(argv):
                print(f"ERROR: {token} requires a file or directory path", file=sys.stderr)
                return None
            path_filter = _resolve_target_path(argv[index + 1])
            index += 2
            continue
        if token == "--next-candidate":
            candidate_index += 1
            index += 1
            continue
        if token == "--candidate-index":
            parsed, index = _parse_int_flag(argv, index, token)
            if parsed is None:
                return None
            candidate_index = max(0, parsed)
            continue
        if token == "--top-k":
            parsed, index = _parse_int_flag(argv, index, token)
            if parsed is None:
                return None
            top_k = max(1, parsed)
            continue
        if token == "--max-snippet-lines":
            parsed, index = _parse_int_flag(argv, index, token)
            if parsed is None:
                return None
            max_snippet_lines = max(0, parsed)
            continue
        if token == "--inline-body":
            inline_body = True
            index += 1
            continue
        if token in {"--verbose", "--no-rerank"}:
            index += 1
            continue
        if token.startswith("-"):
            print(f"ERROR: unsupported context flag: {token}", file=sys.stderr)
            return None
        query_parts.append(token)
        index += 1

    query = " ".join(query_parts).strip()
    if not query:
        print("ERROR: context mode requires a search query", file=sys.stderr)
        return None

    return _ContextArgs(
        query=query,
        path_filter=path_filter,
        candidate_index=candidate_index,
        inline_body=inline_body,
        top_k=max(top_k, candidate_index + 1),
        max_snippet_lines=max_snippet_lines,
    )


def _parse_window_args(argv: list[str]) -> _WindowArgs | None:
    """Parse the historical window arguments while enforcing the line cap."""
    if len(argv) < 3:
        print("ERROR: window mode requires: <file> <start_line> <end_line>", file=sys.stderr)
        return None
    try:
        start = int(argv[1])
        end = int(argv[2])
    except ValueError:
        print("ERROR: start_line and end_line must be integers", file=sys.stderr)
        return None

    pattern = ""
    use_hud_fast_path = False
    allow_fallback = False
    for token in argv[3:]:
        if token == "--hud-symbol":
            use_hud_fast_path = True
        elif token == "--allow-fallback":
            allow_fallback = True
        elif not pattern:
            pattern = token
        else:
            print(f"ERROR: unexpected window argument: {token}", file=sys.stderr)
            return None

    target_file = _resolve_target_path(argv[0])
    if start < 1 or end < start or (end - start + 1) > READ_CODE_MAX_LINES:
        print(f"ERROR: invalid line range: {start}-{end}", file=sys.stderr)
        return None
    return _WindowArgs(target_file, start, end, pattern, use_hud_fast_path, allow_fallback)


def _render_numbered_window(file_path: Path, start: int, end: int) -> int:
    """Print bounded 1-based line-numbered content directly from disk."""
    if not file_path.is_file():
        print(f"ERROR: file not found: {file_path}", file=sys.stderr)
        return 1
    if start < 1 or end < start:
        print(f"ERROR: invalid line range: {start}-{end}", file=sys.stderr)
        return 1
    if (end - start + 1) > READ_CODE_MAX_LINES:
        print(
            f"ERROR: requested window ({end - start + 1} lines) exceeds max {READ_CODE_MAX_LINES} lines",
            file=sys.stderr,
        )
        return 1

    lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
    clamped_end = min(end, len(lines))
    for line_no in range(start, clamped_end + 1):
        print(f"{line_no:6d}\t{lines[line_no - 1]}")
    return 0


def read_code_window(argv: list[str], *, verbose: bool = False) -> int:
    """Read an explicit bounded line window directly from disk without any index refresh."""
    _ = verbose
    parsed = _parse_window_args(argv)
    if parsed is None:
        return 1
    return _render_numbered_window(parsed.file_path, parsed.start_line, parsed.end_line)


def read_code_headings(argv: list[str], *, verbose: bool = False) -> int:
    """Print numbered markdown headings for a markdown file directly from disk."""
    _ = verbose
    if len(argv) != 1:
        print("ERROR: headings mode requires: <markdown_file>", file=sys.stderr)
        return 1
    target_file = _resolve_target_path(argv[0])
    if not target_file.is_file():
        print(f"ERROR: file not found: {target_file}", file=sys.stderr)
        return 1
    if target_file.suffix.lower() not in _MARKDOWN_SUFFIXES:
        print(f"ERROR: not a markdown file: {target_file}", file=sys.stderr)
        return 1
    for line_no, heading in _markdown_heading_lines(target_file):
        print(f"{line_no}\t{heading}")
    return 0


def _resolve_result_path(raw_path: str) -> Path:
    """Resolve a file path returned by Semble relative to REPO_ROOT."""
    candidate = Path(raw_path)
    if candidate.is_absolute():
        return candidate
    return (REPO_ROOT / candidate).resolve()


def _matches_path_filter(result_path: Path, path_filter: Path | None) -> bool:
    """Return True when a candidate path matches an optional file or directory filter."""
    if path_filter is None:
        return True
    try:
        resolved = result_path.resolve()
        return resolved == path_filter or resolved.is_relative_to(path_filter)
    except ValueError:
        return False


def read_code_context(argv: list[str], *, verbose: bool = False) -> int:
    """Delegate semantic context discovery to Semble CLI without legacy vector DBs."""
    _ = verbose
    parsed = _parse_context_args(argv)
    if parsed is None:
        return 1

    search_root = (
        parsed.path_filter
        if parsed.path_filter is not None and parsed.path_filter.is_dir()
        else REPO_ROOT
    )
    cmd = [
        _semble_executable(),
        "search",
        parsed.query,
        str(search_root),
        "-k",
        str(parsed.top_k),
        "--max-snippet-lines",
        str(parsed.max_snippet_lines),
        "--content",
        "all",
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        env=_semble_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
        print(f"ERROR: semble search failed: {detail}", file=sys.stderr)
        return proc.returncode or 1

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        print(f"ERROR: invalid JSON from semble search: {exc}", file=sys.stderr)
        return 1

    raw_results = payload.get("results") if isinstance(payload, dict) else []
    results = [item for item in (raw_results or []) if isinstance(item, dict)]
    if parsed.path_filter is not None:
        filtered = [
            item
            for item in results
            if _matches_path_filter(_resolve_result_path(str(item.get("file_path", ""))), parsed.path_filter)
        ]
        if filtered:
            results = filtered

    if not results:
        print(f"ERROR: no Semble matches found for query: {parsed.query}", file=sys.stderr)
        return 1

    index = min(parsed.candidate_index, len(results) - 1)
    selected = results[index]
    resolved_path = _resolve_result_path(str(selected.get("file_path", "")))
    start_line = int(selected.get("start_line") or 1)
    end_line = int(selected.get("end_line") or start_line)
    score = selected.get("score")

    print(f"file_path: {resolved_path}")
    print(f"lines: {start_line}-{end_line}")
    if score is not None:
        print(f"score: {score}")
    print(f"candidate: {index + 1}/{len(results)}")

    snippet = str(selected.get("content") or "").rstrip()
    if parsed.inline_body and resolved_path.is_file():
        _render_numbered_window(resolved_path, start_line, min(end_line, start_line + READ_CODE_MAX_LINES - 1))
    elif snippet:
        print(snippet)
    return 0


def _parse_find_args(argv: list[str]) -> read_code_cgc.StructuralArgs | None:
    """Parse ``find`` arguments while retaining the historical test seam."""
    return read_code_cgc.parse_args(argv, allowed=_FIND_COMMANDS, mode="find")


def _parse_cgc_find_output(raw_output: str) -> list[read_code_cgc.FindMatch]:
    """Parse repo-local ``cgc find`` results through the adapter."""
    return read_code_cgc.parse_find_output(raw_output, REPO_ROOT)


def init_codegraph_env() -> None:
    """Initialize repository-local CGC state through the adapter."""
    read_code_cgc.init_env(REPO_ROOT)


def _cgc_capture_env() -> dict[str, str]:
    """Return the repository-isolated CGC environment for compatibility tests."""
    from scripts.workflow_evidence import repo_local_tool_env

    return repo_local_tool_env(REPO_ROOT)


def read_code_find(argv: list[str], *, verbose: bool = False) -> int:
    """Run a freshness-guarded CodeGraphContext structural search."""
    _ = verbose
    return read_code_cgc.run_find(argv, REPO_ROOT)


def read_code_analyze(argv: list[str], *, verbose: bool = False) -> int:
    """Run a freshness-guarded CodeGraphContext structural analysis."""
    _ = verbose
    return read_code_cgc.run_analyze(argv, REPO_ROOT)


def _parse_analyze_args(argv: list[str]) -> read_code_cgc.StructuralArgs | None:
    """Parse ``analyze`` arguments while retaining the historical test seam."""
    return read_code_cgc.parse_args(argv, allowed=_ANALYZE_COMMANDS, mode="analyze")


def _parse_cgc_analyze_output(raw_output: str) -> list[read_code_cgc.AnalyzeMatch]:
    """Parse repo-local ``cgc analyze`` results through the adapter."""
    return read_code_cgc.parse_analyze_output(raw_output, REPO_ROOT)


def main(argv: list[str] | None = None) -> int:
    """Dispatch read_code CLI modes: context, window, headings, find, analyze."""
    raw = list(sys.argv[1:] if argv is None else argv)
    verbose = False
    args: list[str] = []
    for token in raw:
        if token == "--verbose":
            verbose = True
        else:
            args.append(token)
    if not args:
        print(
            "Usage: read_code.py <context|window|headings|find|analyze> [args]",
            file=sys.stderr,
        )
        return 1
    mode, rest = args[0], args[1:]
    if mode == "context":
        return read_code_context(rest, verbose=verbose)
    if mode == "window":
        return read_code_window(rest, verbose=verbose)
    if mode == "headings":
        return read_code_headings(rest, verbose=verbose)
    if mode == "find":
        return read_code_find(rest, verbose=verbose)
    if mode == "analyze":
        return read_code_analyze(rest, verbose=verbose)
    if len(args) == 3 and re.fullmatch(r"\d+", args[1]) and re.fullmatch(r"\d+", args[2]):
        return read_code_window(args, verbose=verbose)
    print(f"ERROR: unsupported read_code mode: {mode}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
