#!/usr/bin/env python3
"""PreToolUse hook that denies direct `git diff` commands."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

from hook_guard_command import command_arguments, guarded_command, tool_directory

_GIT_SCOPE_FLAGS = {"-C", "--git-dir", "--work-tree"}


def _emit_deny(reason: str) -> None:
    """Emit a Codex hook denial payload with the provided reason."""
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


def _git_diff_invocation(tokens: list[str], cwd: Path) -> tuple[Path, list[str]] | None:
    """Locate a direct diff and resolve its Git working directory."""
    for index, token in enumerate(tokens):
        if Path(token).name != "git":
            continue
        target = cwd
        cursor = index + 1
        while cursor < len(tokens):
            current = tokens[cursor]
            if current in _GIT_SCOPE_FLAGS:
                if current == "-C" and cursor + 1 < len(tokens):
                    target = target / tokens[cursor + 1]
                cursor += 2
                continue
            if current.startswith("-C") and current != "-C":
                target = target / current[2:]
                cursor += 1
                continue
            if current.startswith("-"):
                cursor += 1
                continue
            break
        if cursor < len(tokens) and tokens[cursor] == "diff":
            return target.resolve(), command_arguments(tokens, cursor + 1)
    return None


def _guard_arguments(args: list[str]) -> list[str]:
    """Preserve the supported diff modes and explicitly separated paths."""
    separator = args.index("--") if "--" in args else len(args)
    options = [arg for arg in args[:separator]
               if arg in {"--cached", "--check", "--stat", "--name-only", "--patch"}
               or arg.startswith("--unified=")]
    if "--staged" in args[:separator]:
        options.append("--cached")
    if separator < len(args) and not {"--check", "--stat", "--name-only", "--patch"}.intersection(options):
        options.append("--patch")
    return [*options, *args[separator:]]


def _uses_git_diff_guard(tokens: list[str]) -> bool:
    """Return whether command tokens already route through git_diff_guard.py."""
    return any(Path(token).name == "git_diff_guard.py" for token in tokens)


def main() -> int:
    """Deny direct git diff calls and require deterministic guard routing."""
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0

    command = str(payload.get("tool_input", {}).get("command", "")).strip()
    if not command:
        return 0

    try:
        tokens = shlex.split(command)
    except ValueError:
        return 0

    invocation = _git_diff_invocation(tokens, tool_directory(payload))
    if invocation is None:
        return 0
    if _uses_git_diff_guard(tokens):
        return 0

    target, args = invocation
    replacement = guarded_command("git_diff_guard.py", target, _guard_arguments(args))
    _emit_deny(f"Direct git diff calls are denied. Use `{replacement}` so output stays bounded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
