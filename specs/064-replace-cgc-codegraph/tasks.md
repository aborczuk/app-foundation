# Tasks: Replace CGC With CodeGraph

**Input**: `specs/064-replace-cgc-codegraph/spec.md`, `specs/064-replace-cgc-codegraph/plan.md`, and `specs/064-replace-cgc-codegraph/spec.json`

## Phase 1: Setup

- [X] T001 Pin the upstream CodeGraph release and package integrity in `package.json` and `package-lock.json`, keeping installation local to the checkout and leaving active agent registration for T004.

## Phase 2: User Story 1 - Current Structural Answers Without Manual Refresh (Priority: P1)

**Goal**: Return current structural evidence from native CodeGraph MCP and expose any pending or unavailable results.

**Independent Test**: Initialize an isolated Python repository and use native MCP to inspect a known relationship before and after an edit and again after a disconnected edit.

**Acceptance Criteria**

- AC1.1: Native MCP lists and invokes symbol, caller, callee, and impact tools, and an open session returns the newly edited relationships without a refresh command.
- AC1.2: After all CodeGraph processes for the fixture have stopped, the first native structural query reflects an edit made during the disconnect.
- AC1.3: During the documented synchronization window, native MCP identifies the pending file. Version, unsupported, and availability signals pass through the structural read interface.

- [X] T002 [US1] Add live MCP transport and fixture checks for exposed structural tools, known Python relationships, pending file notices, and watcher-driven edits in `tests/integration/test_native_codegraph.py` (depends on T001).
- [X] T003 [US1] Extend `tests/integration/test_native_codegraph.py` to prove disconnected first-query reconciliation and removal of obsolete relationships. Run both live cases against the pinned binary before any registration or retirement changes (depends on T002).
- [X] T004 [US1] Switch native CodeGraph registrations in `.codex/config.toml` and test the launch contract in `tests/unit/test_native_codegraph_registration.py`. Keep CodeGraph's telemetry disabled and required structural tools exposed (depends on T003).
- [X] T005 [US1] Prepare the pinned CodeGraph binary in `config/benchmark-codex.Dockerfile` and switch the structural MCP registration in `config/benchmark_profiles.example.yaml`. Preserve target-root resolution and the existing pinned control environment (depends on T004).
- [X] T006 [US1] Migrate supported structural commands in `scripts/read_code.py` and `scripts/read_code_health.py` through one native MCP query adapter, preserving upstream warnings and required result shapes for active callers. Contract-test failure reporting without changing the Semble or direct-read routes (depends on T003).

## Phase 3: User Story 2 - No Repository-Owned Graph Lifecycle (Priority: P2)

**Goal**: Run ordinary repository workflows without a repository-owned structural index.

**Independent Test**: In a clean fixture checkout, bootstrap, validate, edit, and commit while observing process invocations and evidence writes.

**Acceptance Criteria**

- AC2.1: Bootstrap, validation, session start, edits, and commits invoke no repository-owned graph build, locking, warmup, recovery, or refresh procedure and generate no structural freshness evidence.
- AC2.2: Active runtime and packaging have neither CGC nor Kuzu, and active instructions describe CodeGraph's lifecycle. Upstream initialization and documented fallback remain operator actions.
- AC2.3: Retiring CGC leaves Semble cache and generic workflow evidence intact. Historical specifications and audit records stay available.

- [X] T007 [US2] Remove graph warmup, readiness, and repair from `scripts/bootstrap_session.py` and update `tests/unit/test_bootstrap_session.py`. Verify a clean bootstrap still prepares the preserved tooling without launching a structural index (depends on T004 and T006).
- [X] T008 [US2] Remove the graph-refresh hook and graph-only evidence from `scripts/hook_refresh_indexes.py` and `scripts/workflow_evidence.py` and synchronize their hook and closeout consumers. Keep edit tracking and validator evidence and verify normal edit, validation, and commit behavior (depends on T007).
- [X] T009 [US2] Retire unused CGC/Kuzu helpers, dependency declarations in `pyproject.toml`, and their lockfile entries in `uv.lock`. Replace the retired lifecycle contract in `tests/unit/test_cgc_index_lifecycle.py` with active ownership checks and keep shared cache and workflow state intact (depends on T005 and T008).
- [ ] T010 [US2] Update `AGENTS.md` and `docs/governance/shell-hook-guards.md` and supersede other active CGC guidance. Document installation, initialization, process ownership, evidence states, and upstream fallback in `specs/064-replace-cgc-codegraph/quickstart.md` (depends on T009).

## Phase 4: User Story 3 - Preserve the Other Discovery Layers (Priority: P3)

**Goal**: Preserve Semble search, Python diagnostics, and deterministic direct source reads alongside CodeGraph.

**Independent Test**: Exercise all four discovery layers in one initialized checkout, then verify bounded reads still work while the structural service is unavailable.

**Acceptance Criteria**

- AC3.1: Native Semble search, native CodeGraph structural lookup, codebase-lsp diagnostics, and a bounded read each return real evidence in a single checkout.
- AC3.2: When CodeGraph reports pending content or is unavailable, bounded reads return current source without launching recovery.
- AC3.3: Final evidence distinguishes configured servers, tools actually exposed, live invocation results, and contract-only checks.

- [ ] T011 [US3] Verify all four discovery layers through their supported entry points and record all three user stories' acceptance outcomes in `specs/064-replace-cgc-codegraph/quickstart.md`. Repeat live CodeGraph verification using the checked-in launch contract and verify disconnected and unavailable fallback cases (depends on T005, T006, and T010).

## Dependencies & Execution Order

- PL-01: T001–T003 gate all production cutover and CGC retirement.
- PL-02: T004–T006 switch agent, Harbor, and structural command integrations.
- PL-03: T007–T009 remove the repository-owned lifecycle after the cutover.
- PL-04: T010–T011 cover operator guidance and the production acceptance run.
