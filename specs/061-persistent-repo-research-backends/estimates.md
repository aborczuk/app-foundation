# Effort Estimate: Externalize Repository Discovery Lifecycles

**Date**: 2026-11-28 | **Total Points**: 73 | **T-shirt Size**: XL
**Estimated by**: AI (speckit.estimate — post-breakdown pass 2)

## Per-Task Estimates

| Task ID | Points | Seam Boundary | Integration Surface | Rationale |
|---------|--------|---------------|---------------------|-----------|
| T001 | 3 | Semble MCP config & readiness unit tests (`tests/unit/test_semble_mcp_readiness.py`) | `.codex/config.toml`, `scripts/semble_mcp_readiness.py` | Covers config parsing, `auto` approval policy, and all 5 categorized readiness failure modes. |
| T002 | 5 | Semble MCP config hardening & readiness probe (`.codex/config.toml`, `scripts/semble_mcp_readiness.py`) | Local `uv`/`semble` MCP stdio JSON-RPC | One cohesive Stage 1 seam fixing config/approval and implementing categorized MCP readiness checks. |
| T003 | 3 | Live Semble MCP fresh-session integration test (`tests/integration/test_live_semble_mcp_readiness.py`) | Real Semble MCP stdio process & `.codegraphcontext/semble-cache` | Exercises live tool registration and 5 sequential searches reusing one MCP stdio process. |
| T004 | 3 | `read_code` / `hook_refresh_indexes` Semble migration tests (`tests/unit/test_read_code_semble_migration.py`) | `scripts/read_code.py`, `scripts/read_code_health.py`, `scripts/hook_refresh_indexes.py` | Verifies Semble context fallback, vector refresh removal, and preserved `window` behavior. |
| T005 | 2 | `mcp_codebase` no-vector unit tests (`tests/unit/test_mcp_codebase_no_vector.py`) | `src/mcp_codebase/server.py`, `health.py`, `doctor.py` | Ensures LSP (`get_type`, `get_diagnostics`) works with zero `src.mcp_codebase.index` imports. |
| T006 | 5 | `read_code.py` semantic migration seam (`scripts/read_code.py`) | Semble CLI fallback | Split from prior multi-seam task: migrates `context` mode and strips reranker daemon/worker code inside `read_code.py`. |
| T007 | 3 | Vector preflight/refresh removal seam (`scripts/read_code_health.py`, `scripts/hook_refresh_indexes.py`) | `read_code_health.py`, `hook_refresh_indexes.py` | Split from prior multi-seam task: strips legacy vector refresh while keeping CodeGraph freshness until Stage 2. |
| T008 | 3 | `mcp_codebase` LSP decoupling seam (`src/mcp_codebase/server.py`, `health.py`, `doctor.py`) | Pyright LSP tools | Removes legacy `VectorIndexService` imports/tools from the LSP server and health/doctor helpers. |
| T009 | 3 | Legacy semantic module & dep deletion (`src/mcp_codebase/index/`, `indexer.py`, `project_backend_server.py`, `persistence_probe_server.py`, `pyproject.toml`) | Obsolete semantic modules & deps | Split from prior multi-seam task: deletes unreferenced semantic modules and unused Chroma/FastEmbed/FlagEmbedding deps. |
| T010 | 5 | Superseded legacy vector test cleanup (16 test files under `tests/`) | `tests/unit/`, `tests/integration/` | Split from prior multi-seam task: retires or updates all 16 vector/reranker test files cleanly. |
| T011 | 3 | Graphify MCP config & adapter unit tests (`tests/unit/test_graphify_mcp_integration.py`) | `.codex/config.toml`, `.gitignore`, Graphify adapter | Covers `[mcp_servers.graphify]` registration, `graphify-out/` ignore, and adapter contract. |
| T012 | 5 | Graphify installation, registration & live structural parity (`pyproject.toml`, `.gitignore`, `.codex/config.toml`, `tests/integration/test_live_graphify_parity.py`) | `graphifyy[mcp]`, `graphify-mcp`, `graphify update .` | Proves callers, callees, dependencies, hierarchy, impact, blast radius, and update/reload lifecycle before CodeGraph removal. |
| T013 | 5 | Structural caller migration (`scripts/read_code.py`, `scripts/speckit_plan_step.py`) | Graphify (`graphify-mcp` / `graphify-out/graph.json`) | Migrates structural `find`/`analyze` and discovery callers off CodeGraph (`cgc`). |
| T014 | 3 | Zero repo-owned discovery lifecycle tests (`tests/unit/test_no_repo_owned_discovery_lifecycle.py`) | `scripts/`, `scripts/workflow_evidence.py`, `scripts/edit_code.py` | Asserts zero active semantic/graph lifecycle scripts while preserving validation/commit evidence. |
| T015 | 5 | CodeGraph wrapper, config & dep deletion (`scripts/cgc_safe_index.py`, `scripts/cgc_owner.py`, `scripts/hook_refresh_indexes.py`, `scripts/bootstrap_session.py`, `scripts/git_post_commit_refresh.py`, `.codex/config.toml`, `pyproject.toml`) | Obsolete CodeGraph wrappers & deps | Split from prior 13-pt task: deletes repo-owned CodeGraph indexing, locking, and recovery wrappers. |
| T016 | 3 | Transitional freshness removal seam (`scripts/workflow_evidence.py`, `scripts/edit_code.py`, `scripts/hook_posttool_edit_validation.py`) | Validation & commit evidence state | Split from prior 13-pt task: removes transitional discovery freshness state while keeping validation/commit evidence intact. |
| T017 | 5 | Superseded CodeGraph test cleanup (`tests/unit/`, `tests/integration/`) | CodeGraph & refresh test suites | Split from prior 13-pt task: retires or updates CodeGraph lifecycle tests across `tests/`. |
| T018 | 3 | 4-layer ownership governance docs (`AGENTS.md`, `docs/governance/*.md`) | Operator/agent docs & feature 059/060/061 boundaries | Documents Semble + Graphify + LSP + direct disk reads and removes warmed-reranker ownership from 061. |
| T019 | 3 | Benchmark evidence & deletion inventory (`specs/061-persistent-repo-research-backends/quickstart.md`) | Benchmark harness / git diff stats | Records before/after latency, token use, task success, and removed files/LOC/dependencies. |
| T020 | 3 | Final unit + live-backend verification (`scripts/`, `src/`, `tests/`) | `pytest_guard.py`, `ruff_guard.py`, `pyright_guard.py`, `validate_python_docstrings.py` | End-to-end regression pass across Semble MCP, Graphify, LSP, and retrieval guardrails. |

## Breakdown Audit (Pass 1 → Pass 2)

- Prior `T006` (5 → 8 on audit): Split into `T006` (`read_code.py` Semble migration, 5 pts) and `T007` (`read_code_health.py` + `hook_refresh_indexes.py` vector strip, 3 pts).
- Prior `T008` (5 → 8 on audit; 16 vector test files): Split into `T009` (module & dependency deletion, 3 pts) and `T010` (16 legacy vector test files cleanup, 5 pts).
- Prior `T013` (5 → 13 on audit; 9+ scripts + 36 CodeGraph-touching test files): Split into `T015` (CodeGraph wrapper/config/dep deletion, 5 pts), `T016` (transitional freshness strip in `workflow_evidence.py`/`edit_code.py`/`hook_posttool_edit_validation.py`, 3 pts), and `T017` (superseded CodeGraph test cleanup, 5 pts).

## Phase Totals

| Phase | Points | Task Count | Parallel Tasks |
|-------|--------|------------|----------------|
| Phase 1: User Story 1 — Reliable Semble MCP (`PL-01`) | 11 | 3 | 1 |
| Phase 2: User Story 2 — Remove Legacy Semantic Vector (`PL-02`–`PL-03`) | 24 | 7 | 2 |
| Phase 3: User Story 3 — Adopt Graphify & Retire CodeGraph (`PL-04`–`PL-06`) | 29 | 7 | 2 |
| Phase 4: User Story 4 — Thin Ownership Docs, Benchmarks & Verification (`PL-07`–`PL-08`) | 9 | 3 | 2 |
| **Total** | **73** | **20** | **7** |

## Warnings

- Post-breakdown pass 2 settled cleanly: zero tasks score 8 or 13 (every task is 2–5 points).
- Legacy semantic vector deletion (`T009`–`T010`) is gated on `T003` (live Semble MCP 5-query verification), and CodeGraph lifecycle deletion (`T015`–`T017`) is gated on `T012`–`T013` (live Graphify structural parity verification).
