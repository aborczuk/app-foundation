# Feature 061 Quickstart and Corrected Deletion Inventory

Feature 061 makes Semble the semantic-discovery system of record and removes the legacy vector/reranker stack. Feature 060 CodeGraph structural discovery remains active.

## Operator Quickstart

```bash
# Verify Semble MCP readiness and persistent-process reuse.
uv run --no-sync python scripts/semble_mcp_readiness.py --queries 5 --json

# Use Semble for semantic discovery.
uv run --no-sync python scripts/read_code.py context "pipeline driver"

# Use CodeGraph for structural discovery.
uv run --no-sync python scripts/read_code.py find name prepare_triage
uv run --no-sync python scripts/read_code.py analyze calls prepare_triage

# Refresh a stale structural scope through the guarded Feature 060 path.
uv run --no-sync python scripts/cgc_safe_index.py scripts
```

## Corrected Deletion Inventory

- Removed: legacy Chroma vector index, embedding, reranking, persistence-probe, vector-health, and vector-refresh modules and their superseded tests.
- Retained: Semble MCP configuration and readiness coverage.
- Retained: `codegraphcontext`, KuzuDB, `[mcp_servers.codegraph]`, structural `find` / `analyze`, safe indexing, refresh/recovery hooks, freshness evidence, bootstrap integration, and CodeGraph regression tests from Feature 060.
- Removed by corrective T020: Graphify dependency/configuration, Graphify adapters and tests, `graphify-out/`, and documentation that assigned structural ownership to Graphify.

## Verification Boundary

The closeout suite must prove Semble readiness, CodeGraph structural queries and freshness recovery, `codebase-lsp` diagnostics, bounded disk reads, and absence of the legacy semantic-vector stack.
