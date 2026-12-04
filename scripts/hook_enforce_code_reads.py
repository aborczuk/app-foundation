#!/usr/bin/env python3
"""PreToolUse hook: enforce helper-only reads for code/doc files."""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

CODE_EXTENSIONS = {
    ".py",
    ".pyi",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".java",
    ".kt",
    ".go",
    ".rs",
    ".c",
    ".cc",
    ".cpp",
    ".h",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".swift",
    ".scala",
    ".sql",
    ".sh",
    ".bash",
    ".zsh",
}

TEXT_EXTENSIONS = {
    ".md",
    ".markdown",
    ".rst",
    ".txt",
    ".yaml",
    ".yml",
    ".json",
    ".toml",
    ".ini",
    ".cfg",
    ".env",
}

MAX_HELPER_LINES = int(os.environ.get("SPECKIT_READ_CODE_MAX_LINES", "350") or "350")
SCRIPT_DIR = Path(__file__).resolve().parent


def _foundation_run() -> str:
    """Select the installed foundation dependencies while retaining the caller's working directory."""
    return f"uv run --project {shlex.quote(str(SCRIPT_DIR.parent))} --no-sync"


def _emit_deny(reason: str) -> None:
    """Emit a PreToolUse denial with guidance for the blocked command."""
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        )
    )


def _extract_find_policy(command: str) -> tuple[bool, bool] | None:
    """Return broad/root-find and code/doc-target booleans when command invokes find."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None

    if not tokens:
        return None

    try:
        find_idx = tokens.index("find")
    except ValueError:
        return None

    # Allow CodeGraph CLI subcommand usage (for example `uv run cgc find ...`).
    # This guard is intended for filesystem inventory via shell `find`.
    if find_idx > 0 and tokens[find_idx - 1].endswith("cgc"):
        return None
    args = tokens[find_idx + 1 :]
    if not args:
        # `find` with no path defaults to current directory.
        return True, True

    path_tokens: list[str] = []
    expr_tokens: list[str] = []
    parsing_paths = True

    for token in args:
        if parsing_paths and not token.startswith("-") and token not in {"!", "(", ")"}:
            path_tokens.append(token)
            continue
        parsing_paths = False
        expr_tokens.append(token)

    if not path_tokens:
        path_tokens = ["."]

    broad_root = any(token in {".", "./", "/"} for token in path_tokens)

    code_doc_target = False
    for idx, token in enumerate(expr_tokens):
        if token in {"-name", "-iname"} and idx + 1 < len(expr_tokens):
            pattern = expr_tokens[idx + 1].lower()
            if any(pattern.endswith(ext) or pattern.endswith(f"*{ext}") for ext in CODE_EXTENSIONS | TEXT_EXTENSIONS):
                code_doc_target = True

    # `find . -type f` is still broad file inventory over the root.
    if "-type" in expr_tokens and "f" in expr_tokens:
        code_doc_target = True

    if not code_doc_target and broad_root:
        # No explicit filter still scans broadly enough to warrant a deny.
        code_doc_target = True

    return broad_root, code_doc_target


def _extract_candidate_paths(command: str) -> list[str]:
    """Find file-like substrings for the read guard to check against disk."""
    pattern = re.compile(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9_]+)")
    return [m.group(1) for m in pattern.finditer(command)]


def _is_repo_code_doc_file(path_text: str) -> bool:
    """Return whether a path is a repo-local existing code/doc file candidate."""
    if any(ch in path_text for ch in ("$", "*", "?")):
        return False

    path = Path(path_text)
    if not path.is_file():
        return False

    suffix = path.suffix.lower()
    if suffix not in CODE_EXTENSIONS and suffix not in TEXT_EXTENSIONS:
        return False

    return True


def _count_lines(path: Path) -> int:
    """Count text lines without loading the complete file into memory."""
    line_count = 0
    last_byte = b""
    with path.open("rb") as source:
        while chunk := source.read(64 * 1024):
            line_count += chunk.count(b"\n")
            last_byte = chunk[-1:]
    return line_count + int(bool(last_byte and last_byte != b"\n"))


def _native_read_denial(payload: dict[str, object]) -> str | None:
    """Deny native Read requests that would return more than the configured window."""
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    path_text = tool_input.get("file_path") or tool_input.get("path")
    if not isinstance(path_text, str):
        return None

    workdir = Path(str(tool_input.get("workdir") or payload.get("cwd") or Path.cwd()))
    target = Path(path_text)
    if not target.is_absolute():
        target = workdir / target
    if not _is_repo_code_doc_file(str(target)):
        return None

    try:
        total_lines = _count_lines(target)
        offset = int(tool_input.get("offset", 1) or 1)
        start_line = max(1, offset)
        requested_limit = tool_input.get("limit")
        selected_lines = max(0, total_lines - start_line + 1)
        if requested_limit is not None:
            selected_lines = min(selected_lines, max(0, int(requested_limit)))
    except (OSError, TypeError, ValueError):
        return None

    if selected_lines <= MAX_HELPER_LINES:
        return None
    return (
        f"Native Read requests over {MAX_HELPER_LINES} lines are denied. "
        "Retry with an explicit offset and limit that selects at most "
        f"{MAX_HELPER_LINES} lines."
    )


def _extract_read_code_policy(command: str) -> tuple[str, str, int, bool] | None:
    """Extract the read-code mode, target path, window size, and fallback flag."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None

    helper_idx = -1
    helper_mode = ""
    for idx, token in enumerate(tokens):
        if token in {"read_code_context", "read_code_window"}:
            helper_idx = idx
            helper_mode = "context" if token == "read_code_context" else "window"
            break
        if token.endswith("read_code.py"):
            helper_idx = idx
            helper_mode = ""
            break
    if helper_idx == -1:
        return None

    if helper_mode:
        mode = helper_mode
        args = tokens[helper_idx + 1 :]
    else:
        if helper_idx + 1 >= len(tokens):
            return None
        mode = tokens[helper_idx + 1]
        args = tokens[helper_idx + 2 :]
    if mode not in {"context", "window"}:
        return None
    if len(args) < 1:
        return None

    path_text = args[0]
    allow_fallback = "--allow-fallback" in args

    if mode == "context":
        requested_lines = _extract_read_code_context_lines(args)
    else:
        requested_lines = _extract_read_code_window_lines(args)

    return mode, path_text, requested_lines, allow_fallback


def _extract_read_code_context_lines(args: list[str]) -> int:
    """Return the context helper's requested line count."""
    requested_lines = 60
    tail = args[1:]
    for token in tail:
        if token.isdigit():
            requested_lines = int(token)
            break
    return requested_lines


def _extract_read_code_window_lines(args: list[str]) -> int:
    """Return the window helper's requested line count from start/end bounds."""
    if len(args) < 3:
        return 60

    start_line_raw = args[1]
    end_line_raw = args[2]
    if not start_line_raw.isdigit() or not end_line_raw.isdigit():
        return 60

    start_line = int(start_line_raw)
    end_line = int(end_line_raw)
    if end_line < start_line:
        return 60

    return end_line - start_line + 1


def _extract_markdown_read_policy(command: str) -> str | None:
    """Return the target file path if command uses the markdown read helper, else None."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None

    helper_idx = -1
    for idx, token in enumerate(tokens):
        if token.endswith("read_markdown.py"):
            helper_idx = idx
            break
    if helper_idx == -1:
        return None

    args = tokens[helper_idx + 1:]
    if not args:
        return None

    if args[0] == "--headings":
        if len(args) < 2:
            return None
        return args[1]
    else:
        return args[0]


def _uses_legacy_symbol_dump(tokens: list[str]) -> bool:
    """Return whether the command targets the deprecated normal symbols route."""
    for idx, token in enumerate(tokens):
        name = Path(token).name
        if name == "read_code_symbols":
            return True
        if name == "read_code.py" and idx + 1 < len(tokens) and tokens[idx + 1] == "symbols":
            return True
    return False


def main() -> int:
    """Enforce helper-only reads and give the caller a command for its actual target."""
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0

    tool_name = str(payload.get("tool_name", "")).strip()
    if tool_name == "Read":
        reason = _native_read_denial(payload)
        if reason is not None:
            _emit_deny(reason)
        return 0

    tool_input = payload.get("tool_input", {})
    if not isinstance(tool_input, dict):
        return 0
    command = tool_input.get("command", "").strip()
    if not command:
        return 0

    try:
        tokens = shlex.split(command)
    except ValueError:
        return 0

    if _uses_legacy_symbol_dump(tokens):
        _emit_deny(
            "Legacy read_code_symbols invocations are denied. Use scripts/read_code_debug.py "
            "<file_path> for maintenance/debug only."
        )
        return 0

    find_policy = _extract_find_policy(command)
    if find_policy is not None:
        broad_root, code_doc_target = find_policy
        if broad_root and code_doc_target:
            run = _foundation_run()
            markdown = shlex.quote(str(SCRIPT_DIR / "read_markdown.py"))
            _emit_deny(
                "Broad root-level file scans are denied (for example `find . -name '*.py'`). "
                "Use a focused `rg -n <pattern> <path>` search, "
                f"`{run} python {markdown} --headings <absolute-file>` for markdown reads, "
                "or scope inventory to explicit directories (for example `find src tests -name '*.py'`)."
            )
            return 0

    helper_policy = _extract_read_code_policy(command)
    if helper_policy is not None:
        _, target_path, requested_lines, allow_fallback = helper_policy
        if _is_repo_code_doc_file(target_path):
            if requested_lines > MAX_HELPER_LINES:
                _emit_deny(
                    f"read-code helper windows over {MAX_HELPER_LINES} lines are denied. "
                    f"Use a targeted window of {MAX_HELPER_LINES} lines or fewer."
                )
                return 0
            if allow_fallback:
                _emit_deny(
                    "read-code --allow-fallback is denied for repo-local code/doc helper reads. "
                    "Use strict preflight + strict symbol resolution (no --allow-fallback)."
                )
                return 0
        return 0

    markdown_target = _extract_markdown_read_policy(command)
    if markdown_target is not None:
        if _is_repo_code_doc_file(markdown_target):
            return 0

    risky_read_tokens = ("cat ", "nl -ba ", "sed -n", "awk ", "head ", "tail ", "less ", "more ")
    if not any(token in command for token in risky_read_tokens):
        return 0

    # Focused grep/rg searches emit matching lines instead of dumping the whole file.
    # Match both searches at the start of a command and searches in a pipeline.
    if re.search(r"(?:^|[|;&]\s*)(?:\S*/)?(?:grep|rg)\b", command):
        return 0

    workdir = Path(tool_input.get("workdir") or payload.get("cwd") or Path.cwd()).absolute()
    for candidate in _extract_candidate_paths(command):
        target = workdir / candidate
        if _is_repo_code_doc_file(str(target)):
            try:
                total_lines = _count_lines(target)
            except OSError:
                continue
            if total_lines <= MAX_HELPER_LINES:
                continue

            line_range = re.search(r"\bsed\s+-n\s+['\"]?(\d+),(\d+)p", command)
            if line_range is not None:
                selected_lines = int(line_range.group(2)) - int(line_range.group(1)) + 1
                if 0 <= selected_lines <= MAX_HELPER_LINES:
                    continue
            line_limit = re.search(r"\b(?:head|tail)\s+(?:-n\s*|--lines=)(\d+)", command)
            if line_limit is not None and int(line_limit.group(1)) <= MAX_HELPER_LINES:
                continue

            run = _foundation_run()
            reader = shlex.quote(str(SCRIPT_DIR / "read_code.py"))
            _emit_deny(
                f"Unbounded shell reads over {MAX_HELPER_LINES} lines are denied. "
                "Use a targeted `sed -n 'START,ENDp'`/`head -n N` range, or read a bounded "
                f"window with `{run} python {reader} window {shlex.quote(str(target))} START END`. "
                "Use a focused `rg -n <pattern> <path>` search when the file or symbol is unknown."
            )
            return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
