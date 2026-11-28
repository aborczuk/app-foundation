# Combined Plan - 061-persistent-repo-research-backends

_Feature: `061-persistent-repo-research-backends`_
_Source Spec: `spec.md`_
_Artifact: `plan.md`_

[This template documents every section the combined `speckit.plan` step may keep. `scripts/speckit_plan_step.py` prunes unused sections after triage so the emitted `plan.md` contains only the sections required by strategy.]

## Triage

- duplicate: false
- t_shirt_size: l
- risk_level: medium
- reason: Feature 050 registered Semble initially, but did not provide categorized MCP readiness diagnostics, keep read-only auto approval intact, or retire the legacy vector/reranker stack.

## Strategy Contract

```json
{
  "domains": {
    "reasoning": {
      "code patterns": "Migrates remaining semantic discovery callers to Semble and deletes obsolete vector/index/embed/rerank lifecycle modules without touching CodeGraph or LSP responsibilities.",
      "environment": "Hardens `.codex/config.toml` Semble MCP command/args/cwd/env (`--no-sync`, repo-local `UV_CACHE_DIR` and `SEMBLE_CACHE_LOCATION`) and read-only `auto` approval policy for fresh Codex sessions.",
      "ops governance": "Aligns `AGENTS.md`, feature 059 governance docs, and `docs/governance/semble-codebase-research.md` so Semble MCP is the single semantic path and warmed-reranker ownership is no longer assigned to feature 061.",
      "resilience": "Adds categorized Semble MCP readiness diagnostics distinguishing config, executable, cwd, process-start, and tool-registration failures instead of reporting a generic unavailable state.",
      "testing": "Verifies live fresh-session Semble MCP registration and 5-query single-process reuse before legacy removal, plus regression checks for CodeGraph, LSP (`get_type`, `get_diagnostics`), and bounded-read guardrails."
    },
    "relevant": [
      "environment",
      "resilience",
      "code patterns",
      "ops governance",
      "testing"
    ]
  },
  "risk": {
    "external_dependency_uncertainty": "low",
    "human_operator_dependency": "low",
    "overall": "medium",
    "repo_uncertainty": "low",
    "requirement_clarity": "low",
    "runtime_side_effect_risk": "medium",
    "state_data_migration_risk": "low"
  },
  "strategy": {
    "architecture_diagram": true,
    "architecture_strategy": true,
    "expanded_design_notes": false,
    "external_research": false,
    "net_new_surface": false,
    "strategy_reason": "Two-stage migration (stabilize Semble MCP first, then retire the legacy vector/reranker stack across scripts and src/mcp_codebase) benefits from an explicit architecture strategy and flow diagram while staying fully repo-local."
  },
  "triage": {
    "duplicate": false,
    "duplicate_matches": [],
    "duplicate_reason": "Feature 050 registered Semble initially, but did not provide categorized MCP readiness diagnostics, keep read-only auto approval intact, or retire the legacy vector/reranker stack.",
    "risk_level": "medium",
    "tshirt_size": "l"
  }
}
```

## Internal Discovery

### Term: specification

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/scripts/validate_command_script_coverage.py`

stderr:
```text
Loading weights:   0%|          | 0/393 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 393/393 [00:00<00:00, 7892.18it/s]
/Users/andreborczuk/.local/share/uv/python/cpython-3.12-macos-aarch64-none/lib/python3.12/multiprocessing/resource_tracker.py:279: UserWarning: resource_tracker: There appear to be 1 leaked semaphore objects to clean up at shutdown
  warnings.warn('resource_tracker: There appear to be %d '
```

### Term: stable

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/tests/unit/test_read_code_index_refresh.py`

stderr:
```text
Loading weights:   0%|          | 0/393 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 393/393 [00:00<00:00, 14141.26it/s]
/Users/andreborczuk/.local/share/uv/python/cpython-3.12-macos-aarch64-none/lib/python3.12/multiprocessing/resource_tracker.py:279: UserWarning: resource_tracker: There appear to be 1 leaked semaphore objects to clean up at shutdown
  warnings.warn('resource_tracker: There appear to be %d '
```

### Term: semble

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/tests/unit/test_codex_config.py`

stderr:
```text
Loading weights:   0%|          | 0/393 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 393/393 [00:00<00:00, 6933.43it/s]
/Users/andreborczuk/.local/share/uv/python/cpython-3.12-macos-aarch64-none/lib/python3.12/multiprocessing/resource_tracker.py:279: UserWarning: resource_tracker: There appear to be 1 leaked semaphore objects to clean up at shutdown
  warnings.warn('resource_tracker: There appear to be %d '
```

### Term: mcp

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/src/mcp_trello/server.py`

stderr:
```text
Loading weights:   0%|          | 0/393 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 393/393 [00:00<00:00, 6762.92it/s]
/Users/andreborczuk/.local/share/uv/python/cpython-3.12-macos-aarch64-none/lib/python3.12/multiprocessing/resource_tracker.py:279: UserWarning: resource_tracker: There appear to be 1 leaked semaphore objects to clean up at shutdown
  warnings.warn('resource_tracker: There appear to be %d '
```

### Term: legacy

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/scripts/pipeline_driver.py`

stderr:
```text
Loading weights:   0%|          | 0/393 [00:00<?, ?it/s]
Loading weights: 100%|██████████| 393/393 [00:00<00:00, 17402.28it/s]
/Users/andreborczuk/.local/share/uv/python/cpython-3.12-macos-aarch64-none/lib/python3.12/multiprocessing/resource_tracker.py:279: UserWarning: resource_tracker: There appear to be 1 leaked semaphore objects to clean up at shutdown
  warnings.warn('resource_tracker: There appear to be %d '
```

## Relevant Domains

### environment
- Why it matters: Hardens `.codex/config.toml` Semble MCP command/args/cwd/env (`--no-sync`, repo-local `UV_CACHE_DIR` and `SEMBLE_CACHE_LOCATION`) and read-only `auto` approval policy for fresh Codex sessions.
- Required checklist prompts:
  - [ ] Are all secrets loaded from the environment (not files)?
  - [ ] Are setting defaults safe for local-only development?
  - [ ] Is `config.yaml` or equivalent versioned without secrets?
  - [ ] Does startup fail on missing/invalid required configuration?
  - [ ] Is config precedence documented and deterministic?
  - [ ] Are secrets sourced from environment variables (or secret provider) and never logged?
  - [ ] Are defaults safe and environment-appropriate?
  - [ ] Do feature flags have an owner and expiry?
  - [ ] Is production behavior controlled via explicit config (not hardcoded forks)?
  - [ ] Do critical secrets/tokens have an owner and rotation expectations (cadence/trigger)?
  - [ ] Is there a safe, non-secret config fingerprint/version visible at runtime for drift detection?
  - [ ] Are old/rotated secrets revoked or invalidated where applicable?

### resilience
- Why it matters: Adds categorized Semble MCP readiness diagnostics distinguishing config, executable, cwd, process-start, and tool-registration failures instead of reporting a generic unavailable state.
- Required checklist prompts:
  - [ ] Does the system fail gracefully?
  - [ ] Is there clear observability for failure points?
  - [ ] Are retry mechanisms in place for non-critical transient errors?
  - [ ] Does ambiguous state block side effects?
  - [ ] Are degraded modes explicitly defined?
  - [ ] Are dependency exhaustion scenarios handled (timeouts, rate limits, saturation)?
  - [ ] Are retry storms prevented (bounded retries, backoff, circuit breaker)?
  - [ ] Are recovery steps documented and testable?
  - [ ] Are partial-write scenarios prevented (transactions/idempotency) during failure?
  - [ ] Is there a safe manual intervention/runbook path for stuck states?
  - [ ] Are RTO/RPO expectations stated for critical flows/state?
  - [ ] For each critical dependency, is fallback behavior explicitly defined (fail closed/open/degraded/block)?
  - [ ] Are recovery steps validated in a deterministic test or procedural drill?

### code patterns
- Why it matters: Migrates remaining semantic discovery callers to Semble and deletes obsolete vector/index/embed/rerank lifecycle modules without touching CodeGraph or LSP responsibilities.
- Required checklist prompts:
  - [ ] Does every new public symbol have its signature (not just a comment) defined in the sketch before the task is implemented?
  - [ ] Are all new modules placed in the correct layer (domain, service, or adapter)? No cross-layer placement?
  - [ ] Does any single function in the sketch exceed 40 lines? If yes, split into smaller sub-tasks first.
  - [ ] Are there any circular imports introduced by this sketch?
  - [ ] Is any business logic (conditionals, decision-making) present in an adapter or file-IO layer? (prohibited)
  - [ ] Is any external IO (database, API, file system) called from domain or service layers? (prohibited)
  - [ ] Do all public functions have complete type hints (parameters and return type)?
  - [ ] Do all service-layer functions return typed objects, not raw dicts or tuples?
  - [ ] Are state transitions explicit and confined to named operations?
  - [ ] Are side effects isolated from decision logic?
  - [ ] Are public failure modes represented with meaningful typed errors/results?
  - [ ] Are public symbols documented (docstrings with inputs/outputs/errors and examples where non-trivial)?
  - [ ] Is formatting/lint enforcement configured as a gate (not advisory)?
  - [ ] Are error-handling conventions consistent within a module boundary (or explicitly documented if mixed)?

### ops governance
- Why it matters: Aligns `AGENTS.md`, feature 059 governance docs, and `docs/governance/semble-codebase-research.md` so Semble MCP is the single semantic path and warmed-reranker ownership is no longer assigned to feature 061.
- Required checklist prompts:
  - [ ] Does a complete specification (WHAT) exist before implementation?
  - [ ] Has a reuse-first approach been seriously evaluated?
  - [ ] Is versioned documentation included with the feature?
  - [ ] Is there an Architecture Flow diagram for the change?
  - [ ] Is component ownership clear?
  - [ ] Are runbooks present/updated for critical operations?
  - [ ] Is incident response/on-call responsibility defined for critical systems?
  - [ ] Are escalation and communication paths defined (where applicable)?
  - [ ] Is there an ADR (or equivalent) for major architectural decisions?
  - [ ] Are learnings fed back into specs/tests/checklists?
  - [ ] Are any rule exceptions documented with rationale and expiry?

### testing
- Why it matters: Verifies live fresh-session Semble MCP registration and 5-query single-process reuse before legacy removal, plus regression checks for CodeGraph, LSP (`get_type`, `get_diagnostics`), and bounded-read guardrails.
- Required checklist prompts:
  - [ ] Does a deterministic pass/fail oracle exist for this?
  - [ ] If yes, is it implemented as an automated gate (not manual confirmation)?
  - [ ] Are E2E tests run on real infrastructure where critical paths require it (not mocks)?
  - [ ] Is TDD methodology used (test written first) or explicitly justified if not?
  - [ ] Are tests deterministic (no timing races / hidden randomness / external nondeterminism)?
  - [ ] Are flaky tests tracked with an owner and expiry if temporarily quarantined?
  - [ ] Does every bug fix include a regression test targeting the bug class?
  - [ ] Are state transitions (including retries/duplicates/out-of-order) tested where applicable?
  - [ ] Is there at least one reality-check integration test for critical paths?
  - [ ] Are any gate waivers documented with rationale and expiry?
  - [ ] If E2E gates exist, is the E2E environment production-like or are differences explicitly documented?
  - [ ] Are fixtures/test accounts representative of real edge cases and permission models?

## Summary

Deliver Feature 061 ("Externalize Repository Discovery Lifecycles") in three strictly ordered stages:

1. **Stage 1 — Stabilize Semble MCP & Retire Legacy Semantic Vector Stack (`US1`, `US2`, `FR-001`–`FR-007`, `SC-001`–`SC-005`)**:
   - Harden `.codex/config.toml` (`[mcp_servers.semble]`: `uv run --no-sync semble --content all`, repo-local `UV_CACHE_DIR` & `SEMBLE_CACHE_LOCATION`, `approval_mode = "auto"` on `search` and `find_related`) and add `scripts/semble_mcp_readiness.py` categorized readiness diagnostics + live 5-query single-session verification.
   - Migrate `scripts/read_code.py` (`context` mode) off legacy Chroma/reranker onto Semble, decouple `src/mcp_codebase/{server,health,doctor}.py`, and delete `src/mcp_codebase/index/`, `indexer.py`, `project_backend_server.py`, and `persistence_probe_server.py`.
2. **Stage 2 — Adopt Graphify & Retire Repo-Owned CodeGraph Lifecycle (`US3`, `FR-008`–`FR-012`, `SC-006`–`SC-008`)**:
   - Install and evaluate **Graphify** (`graphifyy[mcp]`, `graphify-mcp`, `graphify update .`) against representative callers, callees, dependencies, hierarchy, impact, and blast-radius queries on this repo, register `[mcp_servers.graphify]` in `.codex/config.toml`, and verify/document its `graphify-out/graph.json` update & reload lifecycle.
   - Migrate structural discovery callers off CodeGraph (`cgc`) and delete obsolete repo-owned CodeGraph lifecycle wrappers (`scripts/cgc_safe_index.py`, `scripts/cgc_owner.py`, `scripts/hook_refresh_indexes.py`, transitional CodeGraph freshness state, and unused `codegraphcontext` dependency/tests).
3. **Stage 3 — Thin Ownership Contract, Docs, Benchmark Evidence, & Deletion Inventory (`US4`, `FR-013`–`FR-015`, `SC-008`–`SC-010`)**:
   - Align governance docs (`AGENTS.md`, `docs/governance/*`) to the 4-layer ownership contract (Semble + Graphify + LSP + direct bounded disk reads) and remove warmed-reranker ownership from feature `061`.
   - Produce before/after latency, token-use, and task-success benchmark evidence plus a quantified deletion inventory (removed files, LOC, and dependencies).

## Internal Research

- **`.codex/config.toml` (`[mcp_servers.semble]`)**: Currently invokes `args = ["run", "semble", "--content", "all"]` without `--no-sync` or `UV_CACHE_DIR` and sets `[mcp_servers.semble.tools.search] approval_mode = "approve"` instead of `"auto"` (violating FR-005/SC-003).
- **Legacy semantic vector callers**: `scripts/read_code.py`, `scripts/read_code_health.py`, `scripts/hook_refresh_indexes.py`, `src/mcp_codebase/server.py`, `src/mcp_codebase/index/` (Chroma + `BAAI/bge-reranker-v2-m3` daemon/stdio worker), `src/mcp_codebase/indexer.py`, `src/mcp_codebase/project_backend_server.py`, `src/mcp_codebase/persistence_probe_server.py`.
- **Repo-owned CodeGraph lifecycle to retire after Graphify is proven**: `scripts/cgc_safe_index.py`, `scripts/cgc_owner.py`, `scripts/hook_refresh_indexes.py`, CodeGraph warming in `scripts/bootstrap_session.py`, CodeGraph refresh in `scripts/git_post_commit_refresh.py`, transitional CodeGraph freshness state in `scripts/workflow_evidence.py`, and `[mcp_servers.codegraph]` in `.codex/config.toml`.
- **Target structural backend (Graphify)**: `graphifyy[mcp]` on PyPI provides offline Tree-sitter AST parsing (`graphify update .` → `graphify-out/graph.json`, `GRAPH_REPORT.md`) and a local MCP stdio server (`graphify-mcp --graph <path>/graphify-out/graph.json`). Because `graphify-mcp` loads `graph.json` on startup, Stage 2 explicitly verifies its update/reload boundary and native hook support (`FR-008`, `FR-009`).
- **Unaffected capabilities to preserve (`FR-007`)**: `codebase-lsp` (`pyright_client.py`, `type_tool.py`, `diag_tool.py`, `security.py`, `config.py`), direct bounded disk reads (`read_code.py window`, `read_markdown.py`), and PreToolUse read/validation guardrails.

## Architecture Strategy

Adopt a **4-layer thin-consumer code-reading architecture** where the repository owns zero semantic or structural index-build, watcher, freshness, persistence, recovery, or reranker lifecycles:

- **Semble MCP (`[mcp_servers.semble]`)**: Semantic candidate discovery (`search`, `find_related`) and semantic index/cache lifecycle (`.codegraphcontext/semble-cache`).
- **Graphify MCP (`[mcp_servers.graphify]`)**: Structural discovery (callers, callees, dependencies, hierarchy, impact, blast radius) and graph artifact lifecycle (`graphify-out/`).
- **LSP (`[mcp_servers.codebase-lsp]`)**: Exact language intelligence (`get_type`, `get_diagnostics`) with zero vector or graph DB dependencies.
- **Direct disk readers (`read_code.py window`, `read_markdown.py`)**: Bounded file windows once a path/line anchor is known.
- **Repository code**: Query policy, capability selection, bounded-result handling, and thin adapters only.

## Architecture Diagram

```mermaid
flowchart TD
    Agent[Codex / SpecKit / Antigravity Session] --> SembleMCP["Semble MCP (semantic discovery + cache)"]
    Agent --> GraphifyMCP["Graphify MCP (graphify-mcp: structural discovery + graphify-out/)"]
    Agent --> CodebaseLSP["codebase-lsp (get_type, get_diagnostics)"]
    Agent --> DiskRead["Direct Bounded Disk Reads (read_code.py window, read_markdown.py)"]
    Probe["scripts/semble_mcp_readiness.py"] --> SembleMCP
    SembleMCP --> SembleCache[".codegraphcontext/semble-cache"]
    GraphifyMCP --> GraphOut["graphify-out/graph.json"]
```

## Design Slices

### Slice PL-01 - Harden Semble MCP Config and Categorized Readiness Probe
- Estimate: medium
- Implementation Directive: Update `.codex/config.toml` so `[mcp_servers.semble]` uses `uv run --no-sync semble --content all`, pins `UV_CACHE_DIR` and `SEMBLE_CACHE_LOCATION` inside `.codegraphcontext/`, and sets `approval_mode = "auto"` for both `search` and `find_related`. Create `scripts/semble_mcp_readiness.py` implementing categorized readiness checks (`config`, `executable`, `cwd`, `process_start`, `tool_registration`) over MCP stdio JSON-RPC (`initialize`, `tools/list`, and multi-query `tools/call` verification). Add unit tests for every failure category and live verification confirming fresh-session registration and 5 sequential searches reusing one MCP stdio process (FR-001–FR-005, SC-001–SC-003).

### Slice PL-02 - Migrate read_code and read_code_health off Legacy Semantic Vector Stack
- Estimate: high
- Implementation Directive: Update `scripts/read_code.py` (`context` mode) to use Semble CLI fallback rather than legacy Chroma/reranker daemons, remove `reranker_runtime` / `reranker_daemon` / vector query & preflight code from `scripts/read_code.py` and `scripts/read_code_health.py`, and remove `_refresh_vector` from `scripts/hook_refresh_indexes.py`. Preserve `window`, `headings`, and PreToolUse read guards (FR-001, FR-006, FR-007, SC-004).

### Slice PL-03 - Decouple codebase-lsp and Delete Obsolete Legacy Semantic Vector Modules
- Estimate: medium
- Implementation Directive: Remove legacy `VectorIndexService`, `IndexScope`, and `DEFAULT_VECTOR_DB_PATH` imports/tools from `src/mcp_codebase/server.py`, `src/mcp_codebase/health.py`, and `src/mcp_codebase/doctor.py` while keeping `get_type` and `get_diagnostics` intact. Delete obsolete legacy semantic modules (`src/mcp_codebase/index/`, `src/mcp_codebase/indexer.py`, `src/mcp_codebase/project_backend_server.py`, `src/mcp_codebase/persistence_probe_server.py`), remove unused Chroma/FastEmbed/FlagEmbedding dependencies from `pyproject.toml`, and retire/update superseded vector tests (FR-006, FR-007, FR-012, SC-005).

### Slice PL-04 - Evaluate and Register Graphify MCP as Structural Graph Backend
- Estimate: medium
- Implementation Directive: Add `graphifyy[mcp]` dependency, add `graphify-out/` to `.gitignore`, register `[mcp_servers.graphify]` (`graphify-mcp --graph .../graphify-out/graph.json`, read-only `auto` approval) in `.codex/config.toml`, and run a representative structural evaluation suite comparing Graphify against CodeGraph on callers, callees, dependencies, hierarchy, impact, and blast-radius queries on this repo while verifying Graphify's native update/reload lifecycle (FR-008, FR-009, SC-006).

### Slice PL-05 - Migrate Structural Discovery Callers from CodeGraph to Graphify
- Estimate: medium
- Implementation Directive: Update remaining structural discovery callers (`scripts/read_code.py` `find`/`analyze`, `scripts/speckit_plan_step.py`, and thin adapter helpers) to consume Graphify (`graphify-mcp` / `graphify-out/graph.json`) without invoking CodeGraph (`cgc`) or repository-owned graph refresh commands (FR-009, FR-013, SC-007).

### Slice PL-06 - Delete Repo-Owned CodeGraph Lifecycle Machinery and Transitional Freshness State
- Estimate: high
- Implementation Directive: Once Graphify parity is verified, remove `[mcp_servers.codegraph]` from `.codex/config.toml`, remove `codegraphcontext` dependency from `pyproject.toml`, delete obsolete CodeGraph lifecycle scripts (`scripts/cgc_safe_index.py`, `scripts/cgc_owner.py`, `scripts/hook_refresh_indexes.py`, `scripts/git_post_commit_refresh.py` CodeGraph refresh, CodeGraph warming in `scripts/bootstrap_session.py`), strip transitional discovery freshness state from `scripts/workflow_evidence.py` and `scripts/edit_code.py` (retaining validation/commit evidence), and remove/update superseded CodeGraph tests (FR-010, FR-011, FR-012, SC-007, SC-008).

### Slice PL-07 - Align Governance Docs to Thin 4-Layer Ownership Contract
- Estimate: low
- Implementation Directive: Update `AGENTS.md`, `docs/governance/semble-codebase-research.md`, `docs/governance/shell-hook-guards.md`, `docs/governance/pipeline-driver-readme.md`, `docs/governance/speckit-end-to-end.md`, and `docs/governance/read-code-stdio-worker.md` to establish the 4-layer ownership contract (Semble + Graphify + LSP + direct bounded disk reads) and stop assigning warmed-reranker ownership to feature `061` (FR-007, FR-013).

### Slice PL-08 - Live Verification, Before/After Benchmark Evidence, and Deletion Inventory
- Estimate: medium
- Implementation Directive: Run end-to-end live verification (fresh-session Semble 5-query MCP, Graphify structural queries, `codebase-lsp` `get_type`/`get_diagnostics`, bounded-read guardrails, zero repo-owned semantic/graph lifecycle audit), emit before/after latency/token/task-success benchmark comparison, and record the quantified deletion inventory (files, LOC, dependencies removed) in `specs/061-persistent-repo-research-backends/quickstart.md` (FR-014, FR-015, SC-001–SC-010).

## Plan Completion Summary

- **Selected depth**: Large / medium-risk three-stage migration plan (`architecture_strategy`, `architecture_diagram`, 8 tasking-ready design slices `PL-01`–`PL-08`, no external research needed beyond verified Graphify CLI/MCP contract).
- **Why this depth is sufficient**: Covers all 4 user stories (`US1`–`US4`), all 15 FRs (`FR-001`–`FR-015`), and all 10 SCs (`SC-001`–`SC-010`), strictly gating legacy vector deletion on live Semble MCP verification and CodeGraph lifecycle deletion on live Graphify structural query parity.
- **Next phase**: Re-finalize `plan.md` to refresh `spec.json`, update `tasks.md` / `estimates.md` / `analysis.md` to cover `PL-01`–`PL-08`, register new tasks in `.speckit/task-ledger.jsonl`, and verify all implement-ready gates.
