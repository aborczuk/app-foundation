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

- [ ] T004 [P] [US2] Add failing unit tests verifying `scripts/read_code.py` `context` uses Semble without legacy vector/reranker imports, `scripts/hook_refresh_indexes.py` drops legacy vector refresh, and `window` remains intact in `tests/unit/test_read_code_semble_migration.py` (depends on T003)
- [ ] T005 [P] [US2] Add failing unit tests verifying `src/mcp_codebase/server.py`, `src/mcp_codebase/health.py`, and `src/mcp_codebase/doctor.py` keep `get_type` and `get_diagnostics` with zero `src.mcp_codebase.index` imports in `tests/unit/test_mcp_codebase_no_vector.py` (depends on T003)

### Implementation for User Story 2

- [ ] T006 [US2] Migrate `scripts/read_code.py` (`context` mode) to Semble CLI fallback and remove legacy reranker daemon/worker and Chroma query code from `scripts/read_code.py` (depends on T004)
- [ ] T007 [US2] Strip legacy vector preflight and refresh code from `scripts/read_code_health.py` and `scripts/hook_refresh_indexes.py` while keeping CodeGraph freshness intact until Stage 2 (depends on T004, T006)
- [ ] T008 [US2] Remove legacy vector index imports and tools from `src/mcp_codebase/server.py`, `src/mcp_codebase/health.py`, and `src/mcp_codebase/doctor.py` while keeping `get_type` and `get_diagnostics` working (depends on T005)
- [ ] T009 [US2] Delete obsolete legacy semantic modules (`src/mcp_codebase/index/`, `src/mcp_codebase/indexer.py`, `src/mcp_codebase/project_backend_server.py`, `src/mcp_codebase/persistence_probe_server.py`), remove unused Chroma/FastEmbed/FlagEmbedding deps from `pyproject.toml`, and remove obsolete `read_code_persistence_probe` from `~/.codex/config.toml` (depends on T007, T008)
- [ ] T010 [US2] Retire or update the 16 superseded legacy semantic vector and reranker test files under `tests/unit/` and `tests/integration/` (depends on T009)

**Checkpoint**: Legacy semantic vector/embedding/reranker stack and its obsolete tests are deleted with zero remaining callers.

---

## Phase 3: User Story 3 - Adopt Graphify and Externalize Structural Graph Lifecycle (Priority: P1)

**Goal**: Evaluate and adopt **Graphify** (`graphifyy[mcp]`, `graphify-mcp`, `graphify update .`) as the structural graph backend, prove parity on callers, callees, dependencies, hierarchy, impact, and blast radius, migrate structural callers, and delete all repository-owned CodeGraph indexing, locking, recovery, and transitional freshness machinery.

**Independent Test**: Run representative structural queries (callers, callees, dependencies, hierarchy, impact, blast radius) on Graphify against this repository, verify edits become discoverable through Graphify's native lifecycle with zero repo-owned graph refresh/stale-state commands, and verify all obsolete CodeGraph lifecycle scripts are removed.

### Acceptance Criteria

- Graphify (`graphifyy[mcp]` / `graphify-mcp`) demonstrates callers, callees, dependencies, hierarchy, impact, and blast-radius queries against this repository before CodeGraph is removed (`FR-008`, `SC-006`).
- `.codex/config.toml` registers `[mcp_servers.graphify]` (`graphify-mcp --graph .../graphify-out/graph.json`, read-only `auto` approval), `.gitignore` ignores `graphify-out/`, and Graphify's native update/reload boundary is verified (`FR-009`).
- Normal post-migration edits and structural reads invoke zero `cgc_safe_index.py`, `hook_refresh_indexes.py`, or repo-owned graph refresh/recovery/stale-state logic (`FR-009`, `FR-010`, `FR-011`, `SC-007`, `SC-008`).
- Obsolete CodeGraph lifecycle wrappers, transitional freshness state, `codegraphcontext` dep, and superseded CodeGraph tests are deleted (`FR-010`, `FR-012`, `SC-008`).

### Tests & Implementation for User Story 3

- [ ] T011 [P] [US3] Add failing unit tests for `[mcp_servers.graphify]` config in `.codex/config.toml`, `graphify-out/` gitignore entry, and Graphify structural adapter contract in `tests/unit/test_graphify_mcp_integration.py` (depends on T003)
- [ ] T012 [US3] Add `graphifyy[mcp]` dependency in `pyproject.toml`, ignore `graphify-out/` in `.gitignore`, register `[mcp_servers.graphify]` in `.codex/config.toml`, and add live structural parity verification comparing Graphify on callers, callees, dependencies, hierarchy, impact, and blast radius + verifying Graphify's update/reload lifecycle in `tests/integration/test_live_graphify_parity.py` (depends on T011)
- [ ] T013 [US3] Migrate remaining structural discovery callers (`scripts/read_code.py` `find`/`analyze`, `scripts/speckit_plan_step.py`) from CodeGraph (`cgc`) to Graphify without invoking repo-owned graph refresh commands (depends on T012)
- [ ] T014 [P] [US3] Add failing unit tests asserting zero repo-owned semantic or CodeGraph lifecycle wrappers/refresh hooks remain active and `scripts/workflow_evidence.py` / `scripts/edit_code.py` retain validation/commit evidence without transitional CodeGraph freshness state in `tests/unit/test_no_repo_owned_discovery_lifecycle.py` (depends on T013)
- [ ] T015 [US3] Remove `[mcp_servers.codegraph]` from `.codex/config.toml`, remove `codegraphcontext` from `pyproject.toml`, and delete obsolete CodeGraph lifecycle wrappers (`scripts/cgc_safe_index.py`, `scripts/cgc_owner.py`, `scripts/hook_refresh_indexes.py`, CodeGraph warming in `scripts/bootstrap_session.py`, CodeGraph refresh in `scripts/git_post_commit_refresh.py`) (depends on T010, T013, T014)
- [ ] T016 [US3] Strip transitional discovery freshness state from `scripts/workflow_evidence.py`, `scripts/edit_code.py`, and `scripts/hook_posttool_edit_validation.py` while preserving changed-path tracking and validation/commit evidence (depends on T015)
- [ ] T017 [US3] Retire or update superseded CodeGraph unit and integration tests across `tests/unit/` and `tests/integration/` (depends on T015, T016)

**Checkpoint**: Graphify owns structural graph discovery and all repo-owned CodeGraph lifecycle machinery and obsolete tests are deleted.

---

## Phase 4: User Story 4 - Thin Ownership Docs, Benchmark Evidence, and Final Verification (Priority: P2)

**Goal**: Document the final 4-layer thin ownership contract (Semble + Graphify + LSP + direct bounded disk reads), record before/after benchmark evidence and quantified deletion inventory, and verify all tests and static checks pass.

**Independent Test**: Audit active docs for the 4-layer ownership contract and zero warmed-reranker ownership on feature `061`, verify `quickstart.md` contains benchmark comparison + deleted files/LOC/dependencies inventory, and run the full regression suite.

### Acceptance Criteria

- Active docs (`AGENTS.md`, `docs/governance/*`) state the 4-layer ownership contract (Semble + Graphify + LSP + direct bounded disk reads) and stop assigning warmed-reranker ownership to feature `061` (`FR-007`, `FR-013`).
- Before/after benchmark evidence reports discovery latency, token use, and task success without material regression (`FR-014`, `SC-009`).
- Final deletion inventory quantifies removed discovery files, LOC, and dependencies (`FR-015`, `SC-010`).

### Documentation, Benchmark & Final Verification for User Story 4

- [ ] T018 [P] [US4] Update `AGENTS.md`, `docs/governance/semble-codebase-research.md`, `docs/governance/shell-hook-guards.md`, `docs/governance/pipeline-driver-readme.md`, `docs/governance/speckit-end-to-end.md`, and `docs/governance/read-code-stdio-worker.md` to establish the 4-layer ownership contract (Semble + Graphify + LSP + direct disk reads) and remove warmed-reranker ownership from feature `061` (depends on T017)
- [ ] T019 [P] [US4] Record before/after discovery latency, token-use, and task-success benchmark evidence plus the quantified deletion inventory (files, LOC, dependencies removed) in `specs/061-persistent-repo-research-backends/quickstart.md` (depends on T017)
- [ ] T020 [US4] Run full unit and live-backend regression suite (`scripts/pytest_guard.py`, `scripts/ruff_guard.py`, `scripts/pyright_guard.py`, `scripts/validate_python_docstrings.py`) covering Semble MCP readiness, Graphify structural queries, `codebase-lsp`, retrieval guardrails, and zero repo-owned semantic/graph lifecycle imports across `scripts/`, `src/`, and `tests/` (depends on T018, T019)

**Checkpoint**: Feature `061` is verified end-to-end and ready for closeout.
