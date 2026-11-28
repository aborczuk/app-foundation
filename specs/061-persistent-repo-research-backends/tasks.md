# Tasks: Externalize Repository Discovery Lifecycles

**Input**: `spec.md`, `plan.md`, and `spec.json` in `specs/061-persistent-repo-research-backends/`
**Prerequisites**: Approved plan slices `PL-01` through `PL-08`
**Terminal boundary**: Deliver a thin 4-layer code-reading architecture (Semble MCP for semantic discovery, Graphify MCP for structural discovery, `codebase-lsp` for exact language intelligence, direct disk readers for bounded windows), delete obsolete legacy semantic vector and repo-owned CodeGraph lifecycle machinery, align docs, and record before/after benchmark + deletion inventory evidence.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Task may run in parallel when it changes a different file and has no unsatisfied dependency.
- **[Story]**: Traceability to a specification user story (`US1`–`US4`).

## Phase 1: User Story 1 - Reliable Semble MCP (Priority: P1) 🎯 MVP

**Goal**: Make the standard local Semble MCP dependable in fresh Codex sessions with read-only `auto` approval and categorized readiness diagnostics, verified live with 5 sequential queries on one MCP stdio session before retiring legacy vector code.

**Independent Test**: Run `scripts/semble_mcp_readiness.py --json --queries 5` in a fresh environment and confirm `.codex/config.toml` passes validation, Semble MCP starts via `uv run --no-sync`, registers `search` and `find_related`, completes 5 searches on one process, and categorizes simulated config/executable/cwd/startup/registration failures accurately.

### Acceptance Criteria

- `.codex/config.toml` configures `[mcp_servers.semble]` with `uv run --no-sync semble --content all`, repo-local `UV_CACHE_DIR` and `SEMBLE_CACHE_LOCATION`, and `approval_mode = "auto"` for both `search` and `find_related` (`FR-001`, `FR-002`, `FR-005`, `SC-003`).
- `scripts/semble_mcp_readiness.py` distinguishes `config`, `executable`, `cwd`, `process_start`, and `tool_registration` failures instead of returning a generic unavailable state (`FR-004`).
- Live fresh-session verification registers `search` and `find_related` and completes 5 sequential searches reusing one Semble MCP stdio process without per-query startup (`FR-002`, `FR-003`, `SC-001`, `SC-002`).

### Tests for User Story 1

- [X] T001 [P] [US1] Add failing unit tests for `.codex/config.toml` Semble MCP settings (`--no-sync`, repo-local cache env, `auto` approval on `search` and `find_related`) and every categorized readiness failure (`config`, `executable`, `cwd`, `process_start`, `tool_registration`) in `tests/unit/test_semble_mcp_readiness.py`

### Implementation & Live Verification for User Story 1

- [X] T002 [US1] Update `.codex/config.toml` Semble MCP args/env/approval policy and implement stdlib-only `scripts/semble_mcp_readiness.py` with categorized MCP stdio JSON-RPC readiness and multi-query session checks (depends on T001)
- [X] T003 [US1] Add live-backend Semble MCP integration test verifying fresh-session tool registration and 5 sequential searches reusing one MCP stdio process in `tests/integration/test_live_semble_mcp_readiness.py` (depends on T002)

**Checkpoint**: Semble MCP is verified reliable, non-prompting, and reusable across 5 searches in one session — unlocking legacy semantic vector removal.

---

## Phase 2: User Story 2 - Remove Legacy Semantic Vector Discovery (Priority: P2)

**Goal**: Migrate remaining semantic callers (`read_code.py context`, `read_code_health.py`, `hook_refresh_indexes.py`, `src/mcp_codebase/{server,health,doctor}.py`) off the legacy vector/reranker stack, delete obsolete semantic vector/embedding/reranker modules and dependencies, and retire superseded vector tests.

**Independent Test**: Run normal semantic discovery, bounded `read_code.py window`, and `codebase-lsp` (`get_type`, `get_diagnostics`) tests and verify zero legacy vector imports/initializations occur and all obsolete `src/mcp_codebase/index/` modules are deleted.

### Acceptance Criteria

- Normal semantic discovery uses Semble rather than initializing or querying the legacy Chroma/reranker vector backend (`FR-001`, `FR-006`, `SC-004`).
- `src/mcp_codebase/server.py`, `health.py`, and `doctor.py` retain `get_type` and `get_diagnostics` with zero `src.mcp_codebase.index` dependencies (`FR-007`, `SC-005`).
- Obsolete legacy semantic modules (`src/mcp_codebase/index/`, `src/mcp_codebase/indexer.py`, `src/mcp_codebase/project_backend_server.py`, `src/mcp_codebase/persistence_probe_server.py`), unused Chroma/FastEmbed/FlagEmbedding deps, and superseded vector tests are removed (`FR-006`, `FR-012`, `SC-005`).

### Tests for User Story 2

- [X] T004 [P] [US2] Add failing unit tests verifying `scripts/read_code.py` `context` uses Semble without legacy vector/reranker imports, `scripts/hook_refresh_indexes.py` drops legacy vector refresh, and `window` remains intact in `tests/unit/test_read_code_semble_migration.py` (depends on T003)
- [X] T005 [P] [US2] Add failing unit tests verifying `src/mcp_codebase/server.py`, `src/mcp_codebase/health.py`, and `src/mcp_codebase/doctor.py` keep `get_type` and `get_diagnostics` with zero `src.mcp_codebase.index` imports in `tests/unit/test_mcp_codebase_no_vector.py` (depends on T003)

### Implementation for User Story 2

- [X] T006 [US2] Migrate `scripts/read_code.py` (`context` mode) to Semble CLI fallback and remove legacy reranker daemon/worker and Chroma query code from `scripts/read_code.py` (depends on T004)
- [X] T007 [US2] Strip legacy vector preflight and refresh code from `scripts/read_code_health.py` and `scripts/hook_refresh_indexes.py` while keeping CodeGraph freshness intact until Stage 2 (depends on T004, T006)
- [X] T008 [US2] Remove legacy vector index imports and tools from `src/mcp_codebase/server.py`, `src/mcp_codebase/health.py`, and `src/mcp_codebase/doctor.py` while keeping `get_type` and `get_diagnostics` working (depends on T005)
- [X] T009 [US2] Delete obsolete legacy semantic modules (`src/mcp_codebase/index/`, `src/mcp_codebase/indexer.py`, `src/mcp_codebase/project_backend_server.py`, `src/mcp_codebase/persistence_probe_server.py`), remove unused Chroma/FastEmbed/FlagEmbedding deps from `pyproject.toml`, and remove obsolete `read_code_persistence_probe` from `~/.codex/config.toml` (depends on T007, T008)
- [X] T010 [US2] Retire or update the 16 superseded legacy semantic vector and reranker test files under `tests/unit/` and `tests/integration/` (depends on T009)

**Checkpoint**: Legacy semantic vector/embedding/reranker stack and its obsolete tests are deleted with zero remaining callers.

---

## Phase 3: Corrective Rollback - Retain CodeGraph Structural Discovery (Priority: P1)

**Goal**: Retain Feature 060 CodeGraph structural discovery and freshness lifecycle while keeping the Semble stabilization and legacy semantic-vector deletion delivered by Feature 061.

**Independent Test**: Run representative `read_code.py find` and `analyze` queries through CodeGraph, verify stale content refreshes through the Feature 060 lifecycle, and confirm no Graphify dependency, registration, artifact, adapter, or test remains.

### Acceptance Criteria

- `.codex/config.toml` registers `[mcp_servers.codegraph]` and contains no Graphify registration.
- `scripts/read_code.py` retains Semble for semantic `context` queries and delegates structural `find` / `analyze` queries to CodeGraph.
- Feature 060 CodeGraph ownership, safe indexing, refresh, recovery, and freshness evidence remain active.
- Legacy semantic vector indexing, embedding, reranking, persistence, and health machinery remains deleted.

### Tests & Implementation for User Story 3

- [X] T011 [SUPERSEDED] Historical Graphify configuration and adapter tests; undone by corrective T020.
- [X] T012 [SUPERSEDED] Historical Graphify dependency, registration, artifact, and parity work; undone by corrective T020.
- [X] T013 [SUPERSEDED] Historical migration of structural callers from CodeGraph to Graphify; undone by corrective T020.
- [X] T014 [SUPERSEDED] Historical tests requiring removal of repository-owned CodeGraph lifecycle; undone by corrective T020.
- [X] T015 [SUPERSEDED] Historical deletion of CodeGraph registration, dependency, and lifecycle wrappers; undone by corrective T020.
- [X] T016 [SUPERSEDED] Historical deletion of Feature 060 CodeGraph freshness state; undone by corrective T020.
- [X] T017 [SUPERSEDED] Historical retirement of CodeGraph regression tests; undone by corrective T020.

**Checkpoint**: CodeGraph remains the structural graph owner, Semble remains the semantic owner, and the legacy vector stack remains deleted.

---

## Phase 4: User Story 4 - Thin Ownership Docs, Benchmark Evidence, and Final Verification (Priority: P2)

**Goal**: Document the final 4-layer ownership contract (Semble + CodeGraph + LSP + direct bounded disk reads), record the corrected deletion inventory, and verify all tests and static checks pass.

**Independent Test**: Audit active docs for the 4-layer ownership contract and zero warmed-reranker ownership on feature `061`, verify `quickstart.md` contains benchmark comparison + deleted files/LOC/dependencies inventory, and run the full regression suite.

### Acceptance Criteria

- Active docs (`AGENTS.md`, `docs/governance/*`) state the 4-layer ownership contract (Semble + CodeGraph + LSP + direct bounded disk reads) and stop assigning warmed-reranker ownership to feature `061` (`FR-007`, `FR-013`).
- Before/after benchmark evidence reports discovery latency, token use, and task success without material regression (`FR-014`, `SC-009`).
- Final deletion inventory quantifies removed discovery files, LOC, and dependencies (`FR-015`, `SC-010`).

### Documentation, Benchmark & Final Verification for User Story 4

- [X] T018 [SUPERSEDED] Historical Graphify ownership documentation; corrected by T020 to Semble + CodeGraph + LSP + direct disk reads.
- [X] T019 [SUPERSEDED] Historical Graphify benchmark and deletion inventory; corrected by T020.
- [X] T020 [US4] Correct the Graphify migration by removing Graphify code/config/artifacts/tests, restoring Feature 060 CodeGraph lifecycle and regression coverage, retaining Semble plus legacy-vector deletion, updating active documentation, and running the targeted unit and integration regression suite; the repository owner explicitly waived waiting for a full CGC rebuild during closeout.

**Checkpoint**: Feature `061` is verified end-to-end and ready for closeout.
