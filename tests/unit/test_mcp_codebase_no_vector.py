"""Verify that codebase-lsp owns only Python language-server tools."""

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


def test_mcp_codebase_server_has_no_index_imports() -> None:
    """The language server must not reference legacy vector index modules."""
    text = (REPO_ROOT / "src/mcp_codebase/server.py").read_text(encoding="utf-8")
    for token in FORBIDDEN_TOKENS:
        assert token not in text


def test_codebase_lsp_server_exposes_lsp_tools_without_vector_service(tmp_path: Path) -> None:
    """CodebaseLSPServer must register get_type and get_diagnostics without any vector index service."""
    server = CodebaseLSPServer(project_root=tmp_path, log_base_dir=tmp_path / "logs")
    assert not hasattr(server, "_vector_index_service")

    tools = asyncio.run(server.mcp.list_tools())
    tool_names = {tool.name for tool in tools}
    assert tool_names == {"get_type", "get_diagnostics"}
