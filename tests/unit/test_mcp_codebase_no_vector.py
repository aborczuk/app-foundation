"""Unit tests verifying codebase-lsp server, health, and doctor have zero legacy vector imports."""

from __future__ import annotations

import asyncio
from pathlib import Path

from src.mcp_codebase.server import CodebaseLSPServer

REPO_ROOT = Path(__file__).resolve().parents[2]
FORBIDDEN_TOKENS = (
    "src.mcp_codebase.index",
    "VectorIndexService",
    "build_vector_index_service",
    "register_vector_index_tools",
)


def test_mcp_codebase_server_health_and_doctor_have_zero_index_imports() -> None:
    """server.py, health.py, and doctor.py must not reference legacy vector index modules."""
    for rel in (
        "src/mcp_codebase/server.py",
        "src/mcp_codebase/health.py",
        "src/mcp_codebase/doctor.py",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for token in FORBIDDEN_TOKENS:
            assert token not in text, f"{rel} still references {token!r}"


def test_codebase_lsp_server_exposes_lsp_tools_without_vector_service(tmp_path: Path) -> None:
    """CodebaseLSPServer must register get_type and get_diagnostics without any vector index service."""
    server = CodebaseLSPServer(project_root=tmp_path, log_base_dir=tmp_path / "logs")
    assert not hasattr(server, "_vector_index_service")

    tools = asyncio.run(server.mcp.list_tools())
    tool_names = {tool.name for tool in tools}
    assert "get_type" in tool_names
    assert "get_diagnostics" in tool_names
    assert "search_vector_index" not in tool_names
    assert "refresh_vector_index" not in tool_names
    assert "get_vector_index_status" not in tool_names
