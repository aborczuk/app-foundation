#!/usr/bin/env python3
"""Refresh repository-owned CodeGraphContext scopes after explicit workflow routing."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
_PATCH_PATH = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.MULTILINE)


def _repo_root() -> Path:
    """Return the active repository root."""
    return REPO_ROOT


def _resolve_path(raw_path: str) -> Path:
    """Resolve a hook payload path against the repository root."""
    candidate = Path(raw_path).expanduser()
    return candidate.resolve() if candidate.is_absolute() else (REPO_ROOT / candidate).resolve()


def _collect_changed_paths(payload: dict) -> list[Path]:
    """Extract unique changed paths from supported edit-tool payload shapes."""
    tool_input = payload.get("tool_input") or {}
    raw_paths: list[str] = []
    for key in ("path", "file_path"):
        value = tool_input.get(key)
        if isinstance(value, str):
            raw_paths.append(value)
    values = tool_input.get("paths")
    if isinstance(values, list):
        raw_paths.extend(str(value) for value in values)
    patch = tool_input.get("patch")
    if isinstance(patch, str):
        raw_paths.extend(_PATCH_PATH.findall(patch))
    return list(dict.fromkeys(_resolve_path(path) for path in raw_paths))


def _refresh_env(*, root: Path | None = None) -> dict[str, str]:
    """Return the Feature 060 repository-isolated subprocess environment."""
    try:
        from scripts.workflow_evidence import repo_local_tool_env
    except ModuleNotFoundError:
        from workflow_evidence import repo_local_tool_env

    return repo_local_tool_env((root or REPO_ROOT).resolve())


def _refresh_scopes(paths: list[Path]) -> list[Path]:
    """Return the smallest existing top-level repository scopes covering paths."""
    scopes: list[Path] = []
    root = REPO_ROOT.resolve()
    for path in paths:
        try:
            relative = path.resolve().relative_to(root)
        except ValueError:
            continue
        scope = root / relative.parts[0] if relative.parts else root
        if scope.exists() and scope not in scopes:
            scopes.append(scope)
    return scopes


def _refresh_codegraph(paths: list[Path]) -> list[str]:
    """Refresh affected CodeGraphContext scopes and return bounded failure details."""
    failures: list[str] = []
    safe_index = REPO_ROOT / "scripts" / "cgc_safe_index.py"
    for scope in _refresh_scopes(paths):
        proc = subprocess.run(
            [sys.executable, str(safe_index), str(scope)],
            cwd=str(REPO_ROOT), env=_refresh_env(), capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
            failures.append(f"{scope.relative_to(REPO_ROOT)}: {detail}")
    return failures


def run_refresh_request(payload: dict) -> list[str]:
    """Refresh CodeGraphContext for one structured request and return failures."""
    changed_paths = _collect_changed_paths(payload)
    return _refresh_codegraph(changed_paths) if changed_paths else []


def main() -> int:
    """Read one JSON hook payload, refresh CGC, and emit a compact result."""
    try:
        payload = json.load(sys.stdin)
    except (TypeError, ValueError) as exc:
        print(f"ERROR: invalid refresh payload: {exc}", file=sys.stderr)
        return 1
    failures = run_refresh_request(payload)
    if failures:
        print("ERROR: CodeGraphContext refresh failed", file=sys.stderr)
        for failure in failures[:5]:
            print(f"- {failure}", file=sys.stderr)
        return 1
    print("CodeGraphContext refresh complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
