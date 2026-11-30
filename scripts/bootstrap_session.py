#!/usr/bin/env python3
"""General session bootstrap for Codex-facing repo workflows."""

# ruff: noqa: E402, I001

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from uv_env import repo_uv_env  # noqa: E402


def bootstrap_session(scope_path: Path | None = None) -> dict[str, Any]:
    """Prepare the repo-local UV cache for the session."""
    scope = scope_path or REPO_ROOT
    try:
        env = repo_uv_env()
    except OSError as error:
        return {"scope_path": str(scope), "detail": str(error), "bootstrap_ok": False}
    os.environ["UV_CACHE_DIR"] = env["UV_CACHE_DIR"]
    return {
        "uv_cache_dir": env["UV_CACHE_DIR"],
        "scope_path": str(scope),
        "bootstrap_ok": True,
    }


def main(argv: list[str]) -> int:
    """Run the session bootstrap and report the resulting state."""
    parser = argparse.ArgumentParser(description="Bootstrap Codex-facing repo workflow state")
    parser.add_argument(
        "--scope",
        default=str(REPO_ROOT),
        help="Scope path to report (default: repo root).",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = parser.parse_args(argv)

    summary = bootstrap_session(Path(args.scope).expanduser())
    if not summary["bootstrap_ok"]:
        message = summary["detail"] or "session bootstrap failed"
        print(f"ERROR: {message}", file=sys.stderr)
        if args.json:
            print(json.dumps(summary, separators=(",", ":")))
        return 1

    if args.json:
        print(json.dumps(summary, separators=(",", ":")))
        return 0

    print(f"UV_CACHE_DIR={summary['uv_cache_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
