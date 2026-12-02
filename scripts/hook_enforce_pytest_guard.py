#!/usr/bin/env python3
"""PreToolUse hook: enforce guarded pytest execution through pytest_guard.py."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

from hook_guard_command import command_arguments, guarded_command, tool_directory


def _emit_deny(reason: str) -> None:
    """Emit a deny decision payload for the hook runtime."""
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


def _pytest_arguments(tokens: list[str]) -> list[str] | None:
    """Locate a direct pytest invocation and its arguments."""
    for index, token in enumerate(tokens):
        if Path(token).name == "pytest":
            return command_arguments(tokens, index + 1)
    return None


def _uses_pytest_guard(tokens: list[str]) -> bool:
    """Return whether command tokens already route through pytest_guard.py."""
    return any(Path(token).name == "pytest_guard.py" for token in tokens)


def main() -> int:
    """Deny direct pytest calls and require pytest_guard wrapper usage."""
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

    args = _pytest_arguments(tokens)
    if args is None:
        return 0
    if _uses_pytest_guard(tokens):
        return 0

    target = tool_directory(payload)
    replacement = guarded_command("pytest_guard.py", target, ["run", "--", *args])
    _emit_deny(f"Direct pytest calls are denied. Use `{replacement}` for compact output and full logs on disk.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
