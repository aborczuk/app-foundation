# Specification Analysis Report: Externalize Repository Discovery Lifecycles

**Feature**: `061-persistent-repo-research-backends`
**Date**: 2026-11-28
**Artifacts Analyzed**: `spec.md`, `plan.md`, `spec.json`, `tasks.md`, `estimates.md`
**External Ingress + Runtime Readiness Gate**: `N/A` — Feature `061` configures local stdio MCP servers (`[mcp_servers.semble]`, `[mcp_servers.graphify]`), adds a local readiness probe, and deletes local legacy vector and CodeGraph lifecycle code. No external ingress, webhooks, callbacks, or public endpoints are introduced.

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| A-001 | Stage Gating | LOW | `plan.md`, `tasks.md` | Legacy semantic vector deletion (`T008`) is gated on `T003` (live Semble MCP 5-query verification), and CodeGraph lifecycle deletion (`T013`) is gated on `T010`–`T011` (live Graphify structural parity). | Maintain strict gating so no working discovery capability is removed before its replacement is live-verified. |
| A-002 | Graphify Reload Boundary | LOW | `spec.md`, `plan.md`, `tasks.md` | `graphify-mcp` loads `graphify-out/graph.json` on startup; `T010` explicitly verifies and documents Graphify's native update/reload boundary (`FR-009`). | Verify `graphify update .` and MCP reload behavior during `T010` before deleting CodeGraph wrappers in `T013`. |

## Coverage Summary Table

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 | Yes | T001, T002, T003, T006, T014 | Standard local Semble MCP established as the normal semantic discovery path. |
| FR-002 | Yes | T001, T002, T003 | `.codex/config.toml` hardened (`--no-sync`, repo-local caches) and verified in fresh sessions. |
| FR-003 | Yes | T002, T003 | 5 sequential searches verified reusing one Semble MCP stdio process without per-query startup. |
| FR-004 | Yes | T001, T002 | `scripts/semble_mcp_readiness.py` categorizes `config`, `executable`, `cwd`, `process_start`, and `tool_registration` failures. |
| FR-005 | Yes | T001, T002 | Both `search` and `find_related` set to `approval_mode = "auto"` in `.codex/config.toml`. |
| FR-006 | Yes | T004, T005, T006, T007, T008 | Legacy semantic callers migrated and obsolete vector/index/embed/rerank lifecycle code deleted. |
| FR-007 | Yes | T005, T007, T014, T016 | Retrieval guardrails and LSP (`get_type`, `get_diagnostics`) verified; warmed-reranker ownership removed from feature `061` docs. |
| FR-008 | Yes | T009, T010 | Graphify (`graphifyy[mcp]` / `graphify-mcp`) evaluated on callers, callees, dependencies, hierarchy, impact, and blast radius against this repo. |
| FR-009 | Yes | T010, T011, T013 | Graphify owns its build/update lifecycle (`graphify-out/`); normal workflows invoke zero CodeGraph refresh commands. |
| FR-010 | Yes | T012, T013 | Repo-owned CodeGraph wrappers (`cgc_safe_index.py`, `cgc_owner.py`, `hook_refresh_indexes.py`, bootstrap warming, transitional freshness) deleted. |
| FR-011 | Yes | T012, T013 | Post-migration repository code owns zero semantic or structural index-build, watcher, freshness, persistence, recovery, or reranker lifecycles. |
| FR-012 | Yes | T008, T013 | Unused semantic/vector/graph modules, dependencies (`pyproject.toml`), tests, docs, and config deleted rather than retained as fallback. |
| FR-013 | Yes | T011, T014 | 4-layer thin ownership contract documented (Semble + Graphify + LSP + direct bounded disk reads). |
| FR-014 | Yes | T015 | Before/after latency, token-use, and task-success benchmark evidence recorded in `quickstart.md`. |
| FR-015 | Yes | T015 | Final deletion inventory quantifies removed files, LOC, and dependencies in `quickstart.md`. |

## Constitution Alignment Issues

None. All core constitutional principles are satisfied:
- **Human-First Decisions**: Zero open questions; Graphify explicitly selected by the human owner.
- **Security First**: Read-only `auto` approval scoped strictly to read-only discovery tools; repo-local cache/output isolation preserved.
- **Reuse at Every Scale**: Externalizes semantic lifecycle to Semble MCP and structural lifecycle to Graphify MCP rather than maintaining repo-owned indexing infrastructure.
- **Spec & Process First**: Pipeline and task ledgers synchronized with zero drift.
- **Test Driven Verification First**: Failing unit tests precede implementation (`T001`, `T004`, `T005`, `T009`, `T012`), plus live-backend verification (`T003`, `T010`, `T016`).

## Unmapped Tasks

None. All 20 tasks (`T001`–`T020`, post-breakdown pass 2) map cleanly to `PL-01`–`PL-08` and `FR-001`–`FR-015` / `SC-001`–`SC-010`.

## Metrics

- Total Requirements: 15 (`FR-001`–`FR-015`) + 10 Success Criteria (`SC-001`–`SC-010`)
- Total Tasks: 20 (`T001`–`T020`, 73 story points, max task size 5, zero 8/13 tasks)
- Coverage %: 100% (15/15 FRs, 10/10 SCs)
- Ambiguity Count: 0
- Duplication Count: 0
- Critical Issues Count: 0
- High Issues Count: 0

## Next Actions

1. Re-finalize `plan.md` to refresh `spec.json`, validate `tasks.md`, and register `T011`–`T016` in `.speckit/task-ledger.jsonl`.
2. Verify all implement-readiness gates (`pipeline_ledger.py validate`, `task_ledger.py validate`, `speckit_tasks_gate.py validate-format`, `speckit_gate_status.py --mode implement`, `pipeline_driver.py --phase implement --dry-run`).
3. Feature `061` is ready for branch creation (`061-persistent-repo-research-backends`) and `/speckit.implement` starting at `T001`.
