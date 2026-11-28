# Read-Code Runtime And 4-Layer Discovery Ownership (Feature 061)

> **Status**: Retired legacy Chroma vector index, local `BAAI/bge-reranker-v2-m3` reranker daemon/stdio worker, and CodeGraph (`cgc`) lifecycle wrappers under feature `061-persistent-repo-research-backends`. Feature `061` does **not** own a warmed reranker backend.

## 4-Layer Ownership Contract

| Layer | Canonical Runtime / Entrypoint | Model / Engine | Reuse Boundary |
|---|---|---|---|
| Semantic search | `[mcp_servers.semble]` (`/Users/andreborczuk/app-foundation/.venv/bin/semble --content all`) | `minishlab/potion-code-16M-v2` (CPU, Semble-managed) | Single-process MCP reuse per Codex session; on-disk cache at `.codegraphcontext/semble-cache` |
| Structural graph | `[mcp_servers.codegraph]` (`uv run cgc mcp start`) | CodeGraphContext + KuzuDB | Feature 060 safe indexing, refresh, recovery, and freshness evidence |
| Type & diagnostics | `[mcp_servers.codebase-lsp]` (`src/mcp_codebase/server.py:CodebaseLSPServer`) | Pyright (`PyrightClient`) | Session-scoped LSP server exposing `get_type` and `get_diagnostics` |
| Direct bounded reads | `scripts/read_code.py` (`read_code_window`, `read_code_headings`, `read_code_context`, `read_code_find`, `read_code_analyze`) & `scripts/read_markdown.py` | Direct disk I/O + Semble CLI / CodeGraph fallback | Stateless CLI surface; zero legacy semantic-vector lifecycle |

## Operational Entrypoints & Readiness Gates

- **Semble readiness gate**: `scripts/semble_mcp_readiness.py` (`check_semble_mcp_readiness`) — verifies single-process MCP startup, `tools/list` (`search`, `find_related`) plus sequential `search` queries, and categorizes failures (`config`, `executable`, `cwd`, `process_start`, `tool_registration`).
- **CodeGraph lifecycle gate**: `tests/unit/test_cgc_index_lifecycle.py` and `tests/integration/test_codegraph_recovery.py` verify safe indexing, freshness, recovery, and structural reads.
- **LSP server entrypoint**: `src/mcp_codebase/server.py:create_server` (`get_type`, `get_diagnostics`).

## Startup / Warmup Checklist & Expected Cold Starts

1. Ensure `.venv` has Semble and CodeGraphContext installed (`pyproject.toml` / `uv.lock`).
2. Warm Semble cache once if missing: `SEMBLE_CACHE_LOCATION=.codegraphcontext/semble-cache .venv/bin/semble search "pipeline driver" . -k 3 --max-snippet-lines 0 --content all` (first run builds `.codegraphcontext/semble-cache`; subsequent MCP calls reuse in-process memory in milliseconds).
3. Refresh CodeGraph through `scripts/hook_refresh_indexes.py` or a scoped `scripts/cgc_safe_index.py` call when structural content changes.
4. Start Codex Desktop in the `app-foundation` project directory so `.codex/config.toml` loads `[mcp_servers.semble]`, `[mcp_servers.codegraph]`, and `[mcp_servers.codebase-lsp]`.
