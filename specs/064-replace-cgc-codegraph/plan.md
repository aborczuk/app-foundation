# Combined Plan - 064-replace-cgc-codegraph

_Feature: `064`_
_Source Spec: `spec.md`_
_Artifact: `plan.md`_

[This template documents every section the combined `speckit.plan` step may keep. `scripts/speckit_plan_step.py` prunes unused sections after triage so the emitted `plan.md` contains only the sections required by strategy.]

## Triage

- duplicate: false
- t_shirt_size: l
- risk_level: high
- reason: Features 060 and 061 retained CGC. Feature 062 removed the commit refresh path and still configures CGC in Harbor.

## Strategy Contract

```json
{
  "domains": {
    "reasoning": {
      "api integration": "Map native MCP structural tools and freshness signals and distinguish them from the upstream CLI.",
      "environment": "Resolve the pinned upstream executable and checkout root for desktop, shell, and prepared Harbor images.",
      "ops governance": "Cut over bootstrap, validation, registrations, and active instructions without taking ownership of the new index.",
      "resilience": "Define behavior when the watcher, index, or supported symbol coverage is unavailable.",
      "security": "Verify the upstream package source and disable its usage telemetry in repository-managed invocations.",
      "testing": "Require a live native MCP proof for edits and reconnect before retiring CGC."
    },
    "relevant": [
      "api integration",
      "environment",
      "resilience",
      "testing",
      "security",
      "ops governance"
    ]
  },
  "risk": {
    "external_dependency_uncertainty": "high",
    "human_operator_dependency": "medium",
    "overall": "high",
    "repo_uncertainty": "high",
    "requirement_clarity": "medium",
    "runtime_side_effect_risk": "high",
    "state_data_migration_risk": "medium"
  },
  "strategy": {
    "architecture_diagram": true,
    "architecture_strategy": true,
    "expanded_design_notes": true,
    "external_research": true,
    "net_new_surface": true,
    "strategy_reason": "The native CodeGraph MCP and installation surfaces are new to this repository. Upstream behavior and process ownership determine whether the cutover meets the spec."
  },
  "triage": {
    "duplicate": false,
    "duplicate_matches": [],
    "duplicate_reason": "Features 060 and 061 retained CGC. Feature 062 removed the commit refresh path and still configures CGC in Harbor.",
    "risk_level": "high",
    "tshirt_size": "l"
  }
}
```

## Internal Discovery

### Term: specification

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/039-autonomous-spec-pipeline-upgrade/spec.md`

stderr:
```text
Building app-foundation @ file:///Users/andreborczuk/app-foundation
      Built app-foundation @ file:///Users/andreborczuk/app-foundation
Uninstalled 1 package in 0.72ms
Installed 1 package in 1ms
```

### Term: replace

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/064-replace-cgc-codegraph/spec.md`

### Term: cgc

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/scripts/cgc_safe_index.py`

### Term: upstream

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/039-autonomous-spec-pipeline-upgrade/plan.md`

### Term: codegraph

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/064-replace-cgc-codegraph/spec.md`

## Relevant Domains

### api integration
- Why it matters: Map native MCP structural tools and freshness signals and distinguish them from the upstream CLI.
- Required checklist prompts:
  - [ ] Does the integration discover the valid set via metadata first?
  - [ ] Are error response formats defined for all failure modes?
  - [ ] Are rate limiting requirements quantified with specific thresholds?
  - [ ] For each async external service: does the callback endpoint exist, is auth enforced on it, and is the incoming payload validated before processing?
  - [ ] Does every outbound call define explicit timeout behavior?
  - [ ] Is retry behavior defined per operation, including max attempts and backoff policy?
  - [ ] For any retried or replayable write, is idempotency explicitly enforced?
  - [ ] Are duplicate, delayed, stale, or out-of-order callbacks/responses handled safely?
  - [ ] Does ambiguous or partial external state block downstream side effects until reconciliation?
  - [ ] Are request/response and callback contracts versioned with compatibility expectations documented?
  - [ ] Is a correlation ID propagated across outbound requests and inbound callbacks/events?
  - [ ] Are non-idempotent operations explicitly marked, with duplicate-prevention behavior defined?
  - [ ] Is callback/webhook authentication explicitly defined and enforced before payload processing?
  - [ ] For any workflow/webhook integration (e.g., n8n), are the required secret(s)/token(s) explicitly named in the integration contract and enforced at the boundary (and not hardcoded)?
  - [ ] Are inbound and outbound payloads validated against explicit schemas rather than parsed loosely?
  - [ ] Is the source of truth for externally produced status/result state explicitly identified?

### environment
- Why it matters: Resolve the pinned upstream executable and checkout root for desktop, shell, and prepared Harbor images.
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
- Why it matters: Define behavior when the watcher, index, or supported symbol coverage is unavailable.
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

### testing
- Why it matters: Require a live native MCP proof for edits and reconnect before retiring CGC.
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

### security
- Why it matters: Verify the upstream package source and disable its usage telemetry in repository-managed invocations.
- Required checklist prompts:
  - [ ] Does this pull a secret/token from an environment variable (not code, logs, or committed files)?
  - [ ] Is input validation applied to all untrusted data?
  - [ ] Do all inbound webhook endpoints require authentication (no unauthenticated triggers), and are required secrets/tokens sourced from environment variables (not code or logs)?
  - [ ] Does the error message hide internal system secrets and internals?
  - [ ] Are token scopes/IAM permissions explicitly justified (least privilege)?
  - [ ] Are dependencies scanned for known vulnerabilities where applicable?
  - [ ] For new trust boundaries/integrations/privileged capabilities, was a threat model performed and documented?
  - [ ] Are threat mitigations reflected in tests/checklists (not only in prose)?

### ops governance
- Why it matters: Cut over bootstrap, validation, registrations, and active instructions without taking ownership of the new index.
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

## Summary

Replace CGC with the pinned upstream CodeGraph v1.6.6 release. Prove native Python structural queries, automatic edit synchronization, and disconnected catch-up in an isolated checkout before switching active registrations. Then remove CGC/Kuzu lifecycle code and preserve Semble, LSP, bounded disk reads, and unrelated workflow evidence.

## Internal Research

- Features 060 and 061 retained the CGC runtime. The current inventory includes `scripts/cgc_safe_index.py`, `scripts/cgc_owner.py`, `scripts/cgc_index_repo.py`, `scripts/cgc_doctor.py`, `scripts/hook_refresh_indexes.py`, `scripts/read_code_cgc.py`, and the CGC-backed parts of `scripts/read_code_health.py` and `src/mcp_codebase`. Inventory callers before removal. The LSP entrypoint shares the Python package and must still start.
- `scripts/bootstrap_session.py`, `scripts/hook_posttool_edit_validation.py`, and `scripts/workflow_evidence.py` mix graph readiness with unrelated environment, changed-path, validator, and commit bookkeeping. Feature 062 removed codegraph refresh from commit. Preserve the unrelated bookkeeping and Semble's cache under `.codegraphcontext/`.
- Checked-in agent settings and Harbor's `config/benchmark_profiles.example.yaml` select the structural backend separately. The benchmark image can have the foundation runtime outside the application checkout. Use the actual indexed task checkout for native query resolution and preserve the Semble, LSP, and hook registrations.
- `scripts/read_code.py` serves both direct-source and structural commands. Inventory each remaining structural subcommand and caller. Map required operations to native tools or upstream CLI and retire obsolete CGC-only commands with explicit guidance. Preserve the bounded source reader and the Semble discovery path.

## External Research

- CodeGraph publishes v1.6.6 and documents verifiable release artifacts and npm provenance. Use a versioned installation and keep agent settings in repository-managed declarations. Project initialization is a one-time upstream `codegraph init`, separate from normal bootstrap and edit workflows. [Release](https://github.com/colbymchenry/codegraph/releases/tag/v1.6.6) · [Installation and provenance](https://github.com/colbymchenry/codegraph/blob/v1.6.6/README.md#verified-releases)
- Codex and other MCP hosts launch `codegraph serve --mcp --no-telemetry`. CodeGraph owns its per-project daemon, local SQLite index, watcher, and reconnect reconciliation. Its watcher debounces changes (2 seconds by default). Pending-file output identifies files before synchronization. Upstream documents a watcher-disabled fallback and index-version warnings. Keep upstream notices visible and use bounded source reads when those notices make graph answers unsuitable. [Automatic synchronization](https://github.com/colbymchenry/codegraph/blob/v1.6.6/README.md#key-features) · [Telemetry](https://github.com/colbymchenry/codegraph/blob/v1.6.6/README.md#telemetry)
- v1.6.6 lists `codegraph_explore` by default. Explicitly expose the native callers, callees, impact, and status tools via `CODEGRAPH_MCP_TOOLS` where supported. Check `tools/list` and call each critical operation against the actual version. Documentation describes behavior the live gate must verify. [MCP tools](https://github.com/colbymchenry/codegraph/blob/v1.6.6/README.md#mcp-tools)

## Architecture Strategy

The agent host owns the MCP client session and starts the pinned CodeGraph executable for the target checkout. The upstream server and daemon own readiness, synchronization and the index under `.codegraph/`. Upstream initialization establishes the first usable index. A successful native query with known edges is the readiness check. Normal operations rely on the watcher and reconnect path. Preserve upstream pending, unavailable, index-version, and unsupported-coverage responses. When freshness or coverage cannot be established, the bounded reader gives current source.

Keep the repository's role to installing the dependency, declaring registration, exposing supported tools, testing, and documenting behavior. Semble remains the owner of semantic search. Python LSP remains the owner of diagnostics. Workflow hooks keep changed-path and validation evidence without any graph lifecycle invocation. The separate Harbor runtime locates the executable, while the project being queried resolves to the trial checkout.

## Architecture Diagram

```mermaid
flowchart LR
    Agent[Agent MCP host] --> Server[Upstream CodeGraph MCP server]
    Server --> Daemon[Upstream watcher and daemon]
    Edited[Source changes] --> Daemon
    Daemon --> Index[Checkout-local SQLite index]
    Agent --> Semble[Semble semantic search]
    Agent --> LSP[Python LSP diagnostics]
    Server -->|Pending or unavailable notice| Reader[Bounded source read]
    Reader --> Edited
```

## Expanded Design Notes

- Use an isolated, versioned binary and a temporary Git repository containing Python fixtures. Capture native tool names, arguments, result excerpts, and freshness outcomes. Poll within an explicit deadline tied to the configured debounce. Prove create, modify, rename, and delete by comparing both new and removed edges. Make the pending-window check deliberate so the test does not depend on accidentally querying before synchronization.
- Prove disconnected catch-up separately. End the isolated MCP server and any upstream watcher still associated with that fixture, edit it, and assert the first relevant query after reconnect is current. Use an upstream supported shutdown or isolated direct mode and keep the normal watcher test in the standard configuration. An upstream daemon that remained active would only repeat the live-watch proof.
- Exercise callers, callees, relationships and impact against representative Python fixtures and record any coverage differences. Use the upstream result during the debounce window as the freshness signal. Coverage limitations include dynamic behavior and upstream synthesis timing. Avoid deleting any user cache or evaluating broad CGC cleanup until the live proof passes.
- After cutover, verify bootstrap, validation and commit workflow behavior with no retired process or structural freshness artifact. Check the native tools in each declared registration where runtime evidence is available. Include the prepared Harbor image and separate application working directory in the configuration contract and run a live check where the local Harbor environment is available.
- Document the server entrypoint, daemon reuse, one-time initialization and readiness checklist, cold-start shape, telemetry opt-out, and watcher-disabled behavior. No model, GPU, or precision selection applies to the upstream parser and SQLite index. Retain only active setup guidance and supersede CGC-specific historical guidance by updating its active references.

## Design Slices

### Slice PL-01 - Pin CodeGraph and prove live native behavior
- Estimate: high
- Implementation Directive: Make the versioned upstream binary available for testing without changing active MCP registration. Add contract checks and live MCP cases for supported Python relationships, pending status, automatic watch updates, and disconnected first-query reconciliation. Preserve actual tool evidence and make the passing live proof a dependency of the cutover.

### Slice PL-02 - Switch native registrations and structural commands
- Estimate: high
- Implementation Directive: Point checked-in agent registrations and the prepared Harbor profile at the pinned native CodeGraph server and the correct project root. Expose the needed upstream queries and preserve notices. Map the required structural read commands and callers to upstream operations. Contract-test settings and preserve Semble, LSP, and bounded reads.

### Slice PL-03 - Remove repository-owned CGC lifecycle
- Estimate: high
- Implementation Directive: After native proof and cutover, remove active CGC/Kuzu dependencies, wrappers, bootstrap warming, refresh logic, health architecture, configuration, and graph-only evidence. Preserve cache and generic edit and validation evidence. Scope local state handling to ignore rules and active code, with no recursive cleanup of mixed runtime directories.

### Slice PL-04 - Verify and document the production workflow
- Estimate: medium
- Implementation Directive: Update active agent and operator instructions and the benchmark image setup. Run live native verification again against the cutover, regress the preserved discovery commands, and verify lifecycle absence during bootstrap, edit, validation, and commit. Record each user-story acceptance result and keep historical evidence intact.

## Plan Completion Summary

This is a large, high-risk runtime replacement with six relevant domains. The first tasking dependency is a passing native MCP freshness proof against the pinned version. Tasking should split setup, live evidence, client cutover, lifecycle retirement, and final operating verification into coherent tasks. At plan completion, upstream behavior is documented and live parity remains to be demonstrated.
