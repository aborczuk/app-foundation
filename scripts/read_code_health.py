#!/usr/bin/env python3
"""Native CodeGraph status and transitional CGC lifecycle helpers."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def native_codegraph_status(project_root: Path) -> tuple[int, str]:
    """Report upstream status without starting a repository-owned recovery path."""
    try:
        from scripts import read_code_native
    except ModuleNotFoundError:  # pragma: no cover - direct script execution
        import read_code_native

    return read_code_native.query(project_root, "status", {})


@dataclass(frozen=True)
class _CodegraphHealthProbe:
    """Compact graph-readiness result used by bootstrap and tests."""

    status: str
    detail: str
    recovery_command: str = ""


def codegraph_current_edit_signature(project_root: Path | None = None) -> str:
    """Return the canonical deterministic repository content fingerprint."""
    from scripts.cgc_owner import compute_content_edit_fingerprint

    return compute_content_edit_fingerprint((project_root or REPO_ROOT).resolve())


def codegraph_health_probe(project_root: Path | None = None) -> _CodegraphHealthProbe:
    """Classify the current CodeGraphContext snapshot without mutating it."""
    from src.mcp_codebase.health import classify_graph_health

    root = (project_root or REPO_ROOT).resolve()
    result = classify_graph_health(root).to_dict()
    hint = result.get("recovery_hint") or {}
    recovery = str(hint.get("command") or hint.get("action") or "") if isinstance(hint, dict) else ""
    return _CodegraphHealthProbe(
        status=str(result.get("status") or "unavailable"),
        detail=str(result.get("detail") or "CodeGraphContext status unavailable"),
        recovery_command=recovery,
    )


def codegraph_health_status(project_root: Path | None = None) -> str:
    """Return only the stable CodeGraphContext health status value."""
    status = codegraph_health_probe(project_root).status
    if status == "stale":
        print("Repository content changed; marking codegraph stale.", file=sys.stderr)
    return status


def codegraph_status_payload(project_root: Path | None = None) -> dict[str, object]:
    """Return a compact operator-facing CodeGraphContext status payload."""
    probe = codegraph_health_probe(project_root)
    return {
        "status": probe.status,
        "detail": probe.detail,
        "recovery_command": probe.recovery_command,
    }


def codegraph_supports_file(file_path: Path) -> bool:
    """Return whether CodeGraphContext supports the file extension."""
    return file_path.suffix.lower() in {
        ".c", ".cpp", ".go", ".h", ".hpp", ".java", ".js", ".jsx",
        ".mjs", ".py", ".pyi", ".rs", ".ts", ".tsx",
    }


def ensure_codegraph_fresh_for_read(repo_root: Path | None = None) -> bool:
    """Refresh stale CGC scopes before authoritative reads and fail closed."""
    try:
        from scripts import workflow_evidence as evidence
    except ModuleNotFoundError:
        import workflow_evidence as evidence

    root = (repo_root or REPO_ROOT).resolve()
    stale_scopes = evidence.stale_scopes_for_backend(root, "codegraph")
    if not stale_scopes:
        return True
    safe_index = root / "scripts" / "cgc_safe_index.py"
    signature = codegraph_current_edit_signature(root)
    env = evidence.repo_local_tool_env(root)
    for scope in stale_scopes:
        scope_dir = root / scope
        if not scope_dir.is_dir():
            evidence.mark_scope_current(root, backend="codegraph", scope=scope, edit_signature=signature)
            continue
        proc = subprocess.run(
            [sys.executable, str(safe_index), str(scope_dir)],
            cwd=str(root), env=env, capture_output=True, text=True, check=False,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()
            evidence.mark_scope_unverifiable(root, backend="codegraph", scope=scope, error=detail)
            print(f"ERROR: codegraph freshness refresh failed for {scope}: {detail}", file=sys.stderr)
            return False
        evidence.mark_scope_current(root, backend="codegraph", scope=scope, edit_signature=signature)
    return True
