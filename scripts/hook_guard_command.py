"""Build commands that run Foundation guards against the tool's checkout."""

import shlex
from pathlib import Path
from typing import Any

FOUNDATION = Path(__file__).resolve().parents[1]


def tool_directory(payload: dict[str, Any]) -> Path:
    """Resolve the shell tool's working directory from the hook event."""
    cwd = Path(payload.get("cwd") or Path.cwd())
    return (cwd / (payload["tool_input"].get("workdir") or ".")).resolve()


def guarded_command(script: str, target: Path, args: list[str]) -> str:
    """Use the installed Foundation environment while addressing the target."""
    return shlex.join([
        "uv", "run", "--project", str(FOUNDATION), "--no-sync", "python",
        str(FOUNDATION / "scripts" / script), "--target-root", str(target), *args,
    ])


def command_arguments(tokens: list[str], start: int) -> list[str]:
    """Extract arguments for the invocation up to the next shell operator."""
    args = []
    for token in tokens[start:]:
        if token in {"&&", "||", "|", ";", "&", ">", ">>", "<"}:
            break
        args.append(token)
    return args
