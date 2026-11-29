# Feature Specification: Replace CGC with Upstream CodeGraph

**Feature Branch**: `064-replace-cgc-codegraph`  
**Created**: 2026-11-28  
**Status**: Draft  
**Input**: User description: "Replace CodeGraphContext (CGC) with colbymchenry/codegraph (https://github.com/colbymchenry/codegraph) as the structural code graph backend. Configure upstream CodeGraph tooling to own indexing and automatic freshness so repository users never manually manage index updates. Remove repository-owned CGC and Kuzu lifecycle machinery, including safe-index and owner wrappers, index/rebuild helpers, CodeGraph refresh hooks, bootstrap warming, freshness evidence, health/recovery orchestration, CGC dependencies and configuration, and superseded tests and documentation. Preserve Semble semantic discovery, codebase-lsp diagnostics, and direct bounded disk reads. Require contract coverage plus a live-backend verification proving structural queries reflect source edits without a repository-owned refresh command."

## One-Line Purpose *(mandatory)*

Repository users query a current structural code graph without operating or repairing a repository-owned index lifecycle.

## Consumer & Context *(mandatory)*

Coding agents and repository maintainers consume structural code intelligence during local development and agent sessions in an initialized checkout.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Current Structural Answers Without Manual Refresh (Priority: P1)

As a coding agent, I can query callers, callees, symbol relationships, and change impact after source edits without running a repository-owned refresh command.

**Why this priority**: Removing manual index management is the primary reason to replace CGC, and stale structural answers would make every later cleanup unsafe.

**Independent Test**: Start the real structural backend against an initialized checkout, query a known relationship, edit the involved source, wait for the backend's documented freshness interval, and prove a native structural query reflects the edit without invoking any repository refresh or rebuild helper.

**Acceptance Scenarios**:

1. **Given** an initialized checkout and a running CodeGraph MCP session, **When** a supported source file is created or modified, **Then** a native structural query reflects the new symbols and relationships after the documented automatic synchronization interval without a repository-owned refresh command.
2. **Given** a supported source file was changed while no CodeGraph MCP session was running, **When** the next session issues its first structural query, **Then** the backend reconciles the checkout before returning a current answer without a repository-owned refresh command.
3. **Given** an edited file is still inside the backend's synchronization window, **When** a structural query could include stale information from that file, **Then** the response identifies the pending or stale file so the agent can use a direct bounded read instead of silently trusting stale graph data.

---

### User Story 2 - No Repository-Owned Graph Lifecycle (Priority: P2)

As a repository maintainer, I can install, bootstrap, validate, and commit changes without maintaining CGC, Kuzu, graph refresh hooks, graph freshness evidence, or graph recovery wrappers.

**Why this priority**: Once current structural answers are proven, deleting the duplicate lifecycle is the maintenance reduction the replacement is intended to deliver.

**Independent Test**: From a clean checkout, complete normal bootstrap, validation, and commit workflows and verify that no repository-owned command creates, refreshes, warms, repairs, or records freshness for the structural index.

**Acceptance Scenarios**:

1. **Given** a clean checkout with the adopted CodeGraph dependency available, **When** repository bootstrap and validation run, **Then** they do not call CGC, Kuzu, or repository-owned structural index lifecycle helpers.
2. **Given** source files are edited and committed, **When** edit and commit hooks run, **Then** no hook rebuilds a structural graph or writes repository-owned structural freshness evidence.
3. **Given** the retired CGC lifecycle is removed, **When** the repository's active configuration, dependencies, tests, and operator documentation are inspected, **Then** they contain no active CGC or Kuzu runtime contract and describe CodeGraph as the structural backend owner.

---

### User Story 3 - Preserve the Other Discovery Layers (Priority: P3)

As a coding agent, I retain semantic discovery, Python diagnostics, and deterministic bounded source reads while structural discovery moves to CodeGraph.

**Why this priority**: The replacement must narrow structural ownership without regressing the independent tools used for semantic, diagnostic, or direct-source evidence.

**Independent Test**: Exercise Semble search, codebase-lsp diagnostics, bounded disk reads, and a CodeGraph structural query in one checkout and verify each layer remains available with distinct ownership.

**Acceptance Scenarios**:

1. **Given** the CodeGraph replacement is installed, **When** an agent uses the repository's supported discovery layers, **Then** Semble serves semantic search, CodeGraph serves structural relationships, codebase-lsp serves Python diagnostics, and bounded disk readers return source directly.
2. **Given** CodeGraph is unavailable or reports a pending file, **When** an agent needs current source text, **Then** bounded disk reads remain usable without starting a repository-owned graph recovery flow.

### Edge Cases

- A file watcher is unavailable or deliberately disabled: CodeGraph may require its documented upstream fallback, but the repository must not recreate a watcher, refresh daemon, or freshness ledger.
- CodeGraph is upgraded beyond the extraction version that built an existing graph: the upstream version warning and rebuild guidance remain authoritative, and repository hooks must not silently rebuild it.
- A source file is renamed or deleted: automatic synchronization or reconnect reconciliation must remove the obsolete structural facts.
- Multiple agent clients use the same checkout: they must use CodeGraph's supported single-writer or shared-daemon behavior rather than repository-owned locking.
- A language or path is unsupported or excluded: structural queries must report the limitation without implying complete coverage, while bounded disk reads remain available.
- The checkout contains unrelated `.codegraphcontext/` state used by another preserved tool: CGC-specific state may be removed, but shared Semble or workflow state must not be deleted wholesale.

## Flowchart *(mandatory)*

```mermaid
flowchart TD
    A[Agent or maintainer opens an initialized checkout] --> B{Requested capability}
    B -->|Semantic search| C[Semble returns candidates]
    B -->|Python diagnostics| D[codebase-lsp returns diagnostics]
    B -->|Current source text| E[Bounded disk reader returns source]
    B -->|Structural relationship| F{CodeGraph available}
    F -->|No| G[Report structural backend unavailable]
    G --> E
    F -->|Yes| H{Changes occurred while disconnected}
    H -->|Yes| I[CodeGraph reconciles on connection or first query]
    H -->|No| J{Edited file pending automatic sync}
    I --> J
    J -->|Yes| K[CodeGraph identifies pending or stale file]
    K --> E
    J -->|No| L[CodeGraph returns current structural answer]
    A --> M{Repository workflow runs}
    M -->|Bootstrap or validation| N[Run without CGC or graph lifecycle helper]
    M -->|Edit or commit hook| O[Run without graph refresh or freshness evidence]
    M -->|Configuration review| P[Only upstream CodeGraph owns structural lifecycle]
```

## Data & State Preconditions *(mandatory)*

- A local repository checkout exists and the adopted CodeGraph backend supports at least the source language used by the live verification fixture.
- CodeGraph has been installed, registered for the agent environment, and initialized for the checkout before structural queries are expected to succeed.
- The source files used for a structural query are not intentionally excluded by repository or CodeGraph indexing rules.
- Semble cache state and workflow evidence that share `.codegraphcontext/` remain distinguishable from retired CGC-specific state.

## Inputs & Outputs *(mandatory)*

| Direction | Description | Format |
| :-- | :-- | :-- |
| Input | A repository checkout, source changes, and a semantic, structural, diagnostic, or direct-read request | Caller-defined |
| Output | Current code evidence from the layer that owns the requested capability, including an explicit freshness or availability warning when structural evidence is not current | Caller-defined |

## Constraints & Non-Goals *(mandatory)*

**Must NOT**:
- Must NOT add a repository-owned watcher, graph daemon, index lock, refresh hook, rebuild wrapper, bootstrap warmup, freshness ledger, or recovery orchestrator around CodeGraph.
- Must NOT silently present structural results as current while CodeGraph reports affected files as pending, stale, unsupported, or unavailable.
- Must NOT remove or repurpose Semble semantic discovery, codebase-lsp diagnostics, bounded disk reads, or unrelated workflow state merely because they share a directory with retired CGC state.

**Adopted dependencies** *(include if feature uses external tools/packages to deliver capability)*:
- [colbymchenry/codegraph](https://github.com/colbymchenry/codegraph) provides the structural graph, MCP query surface, automatic file watching, reconnect reconciliation, and freshness signaling; the repository must install, register, initialize, verify, test, and document this integration.

**Out of scope** *(things this feature genuinely does not do, even via external tools)*:
- Replacing Semble semantic search, codebase-lsp diagnostics, or direct bounded disk readers.
- Reimplementing CodeGraph's parser, storage engine, file watcher, daemon, synchronization algorithm, or upgrade policy inside this repository.
- Guaranteeing structural coverage for languages or paths that upstream CodeGraph does not support or intentionally excludes.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The repository MUST adopt `colbymchenry/codegraph` as the sole active owner of structural symbol, caller, callee, relationship, and change-impact queries.
- **FR-002**: Normal agent sessions MUST receive structural updates through CodeGraph's automatic watcher and reconnect reconciliation without invoking a repository-owned or user-managed refresh command.
- **FR-003**: Structural query results MUST expose CodeGraph's pending, stale, version-mismatch, unsupported, and unavailable signals rather than suppressing them or replacing them with repository-derived freshness claims.
- **FR-004**: The replacement MUST remove active CGC and Kuzu dependencies, registrations, configuration, adapters, index builders, safe-index and owner wrappers, refresh integrations, bootstrap warming, health and recovery orchestration, and structural freshness evidence owned by this repository.
- **FR-005**: Edit, validation, commit, bootstrap, and session-start workflows MUST complete without building, refreshing, warming, repairing, locking, or recording freshness for a repository-owned structural index.
- **FR-006**: Active agent instructions, operator documentation, examples, and tests MUST identify CodeGraph as the structural owner and MUST NOT instruct users or agents to run retired CGC lifecycle commands.
- **FR-007**: The replacement MUST preserve Semble as the semantic discovery owner, codebase-lsp as the Python diagnostics owner, and bounded disk readers as the deterministic current-source owner.
- **FR-008**: Removal of CGC-specific state MUST preserve unrelated Semble cache state, workflow evidence, and other active state that resides beneath `.codegraphcontext/`.
- **FR-009**: Contract tests MUST verify the CodeGraph registration and ownership boundary, the absence of repository-owned graph lifecycle invocations, preservation of the other discovery layers, and safe handling of freshness and availability signals.
- **FR-010**: At least one live-backend test MUST invoke the real CodeGraph backend, change a supported source relationship, and prove a native structural query reflects the change without any repository-owned refresh command.
- **FR-011**: The live-backend test MUST separately verify a change made while CodeGraph is disconnected is reconciled automatically on the next session or first query.
- **FR-012**: The verification record MUST distinguish configuration evidence from successful native CodeGraph tool invocation; configuration or mocked responses alone MUST NOT be reported as live-backend success.
- **FR-013**: If automatic watching is unavailable, the repository MUST surface CodeGraph's documented upstream limitation or fallback without adding a replacement repository-owned lifecycle.
- **FR-014**: Historical specifications and audit records MAY remain immutable, but all active runtime, governance, and operator surfaces MUST clearly supersede their CGC lifecycle guidance.

### Key Entities *(include if feature involves data)*

- **Structural graph**: CodeGraph-owned representation of supported files, symbols, relationships, and impact paths for one initialized checkout.
- **Freshness signal**: CodeGraph-owned indication that files are pending synchronization, the extraction engine changed, or current structural coverage cannot be guaranteed.
- **Discovery layer**: One of the independently owned semantic, structural, diagnostic, or direct-source capabilities available to agents.
- **Retired CGC lifecycle**: Repository-owned code, configuration, state, evidence, tests, and documentation that previously created, refreshed, warmed, locked, diagnosed, or repaired the CGC/Kuzu graph.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A live CodeGraph query reflects a created, modified, renamed, and deleted supported source relationship after automatic synchronization or reconnect reconciliation, with zero repository-owned refresh commands invoked.
- **SC-002**: Repository search and clean-checkout verification find zero active CGC/Kuzu runtime dependencies, registrations, lifecycle entrypoints, refresh-hook calls, bootstrap warmups, or structural freshness evidence producers.
- **SC-003**: Bootstrap, targeted validation, and commit-hook test suites complete with zero structural index lifecycle side effects from repository-owned code.
- **SC-004**: Semble semantic search, codebase-lsp diagnostics, bounded disk reads, and native CodeGraph structural queries each pass their ownership-specific verification.
- **SC-005**: Every contract test for the structural integration is paired with at least one passing live-backend verification of the critical automatic-freshness path.
- **SC-006**: Active instructions and operator documentation contain zero directions to run retired CGC refresh, rebuild, warmup, doctor, or recovery commands.

## Definition of Done *(mandatory)*

This feature is shipped in the production developer workflow when native CodeGraph queries stay current across live and disconnected edits without repository-owned refresh operations, all retired CGC/Kuzu lifecycle surfaces are inactive, and the preserved discovery layers pass verification.
