#!/usr/bin/env python3
"""Native CodeGraph status for the operator CLI."""

from __future__ import annotations

from pathlib import Path


def native_codegraph_status(project_root: Path) -> tuple[int, str]:
    """Report upstream status without starting a repository-owned recovery path."""
    try:
        from scripts import read_code_native
    except ModuleNotFoundError:  # pragma: no cover - direct script execution
        import read_code_native

    return read_code_native.query(project_root, "status", {})


