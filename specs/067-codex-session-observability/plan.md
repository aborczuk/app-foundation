# Combined Plan - 067-codex-session-observability

_Feature: `067`_
_Source Spec: `spec.md`_
_Artifact: `plan.md`_

[This template documents every section the combined `speckit.plan` step may keep. `scripts/speckit_plan_step.py` prunes unused sections after triage so the emitted `plan.md` contains only the sections required by strategy.]

## Triage

- duplicate: false
- t_shirt_size: l
- risk_level: high
- reason: 062 handles benchmark artifacts and export, not general session capture or a persistent self-hosted dashboard.

## Strategy Contract

```json
{
  "domains": {
    "reasoning": {
      "environment": "Operator setup and service configuration must be reproducible.",
      "observability": "End-to-end trace, timing and exporter diagnostics are the feature.",
      "security": "Full private transcripts and ingestion credentials require explicit destination and access controls.",
      "storage": "Persistent project data must survive restart.",
      "testing": "Live Desktop, CLI, Langfuse and Harbor tests must establish actual coverage."
    },
    "relevant": [
      "security",
      "observability",
      "testing",
      "storage",
      "environment"
    ]
  },
  "risk": {
    "external_dependency_uncertainty": "high",
    "human_operator_dependency": "medium",
    "overall": "high",
    "repo_uncertainty": "medium",
    "requirement_clarity": "low",
    "runtime_side_effect_risk": "high",
    "state_data_migration_risk": "medium"
  },
  "strategy": {
    "architecture_diagram": true,
    "architecture_strategy": true,
    "expanded_design_notes": true,
    "external_research": true,
    "net_new_surface": true,
    "strategy_reason": "New self-hosted operator dashboard integrates multiple runtimes and external services; document coverage, persistence, and evidence boundaries."
  },
  "triage": {
    "duplicate": false,
    "duplicate_matches": [
      "062-benchmark-execution-analytics"
    ],
    "duplicate_reason": "062 handles benchmark artifacts and export, not general session capture or a persistent self-hosted dashboard.",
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

### Term: self-hosted

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/067-codex-session-observability/spec.md`

### Term: codex

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/scripts/speckit_codex_handoff_runner.py`

### Term: session

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/scripts/speckit_tasking_codex_runner.py`

### Term: observability

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/030-vector-db-observability/spec.md`

## Relevant Domains

### security
- Why it matters: Full private transcripts and ingestion credentials require explicit destination and access controls.
- Required checklist prompts:
  - [ ] Does this pull a secret/token from an environment variable (not code, logs, or committed files)?
  - [ ] Is input validation applied to all untrusted data?
  - [ ] Do all inbound webhook endpoints require authentication (no unauthenticated triggers), and are required secrets/tokens sourced from environment variables (not code or logs)?
  - [ ] Does the error message hide internal system secrets and internals?
  - [ ] Are token scopes/IAM permissions explicitly justified (least privilege)?
  - [ ] Are dependencies scanned for known vulnerabilities where applicable?
  - [ ] For new trust boundaries/integrations/privileged capabilities, was a threat model performed and documented?
  - [ ] Are threat mitigations reflected in tests/checklists (not only in prose)?

### observability
- Why it matters: End-to-end trace, timing and exporter diagnostics are the feature.
- Required checklist prompts:
  - [ ] Does the application emit its `run_id` on startup?
  - [ ] Is logging structured (JSON/JSONL)?
  - [ ] Do logs include enough context to diagnose a silent failure?
  - [ ] Do logs include run_id/request_id/operation_id for correlation?
  - [ ] Are key business events emitted as structured events (where applicable)?
  - [ ] Are alerts actionable and linked to a runbook/response?
  - [ ] Can stalls/missing signals be detected?
  - [ ] Do long-running build/index/embed/write paths emit stage markers, batch counts, and completion timing?
  - [ ] Are default success logs concise, with full command/path detail emitted only in explicit verbose mode?
  - [ ] Are secrets and sensitive values redacted?
  - [ ] Can critical flows be reconstructed from logs/metrics?
  - [ ] Do critical paths emit latency + error rate + throughput metrics?
  - [ ] Are saturation signals emitted for constrained resources (queues, DB locks, worker pools) where applicable?
  - [ ] Are log/metric retention windows explicit and access controlled?

### testing
- Why it matters: Live Desktop, CLI, Langfuse and Harbor tests must establish actual coverage.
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

### storage
- Why it matters: Persistent project data must survive restart.
- Required checklist prompts:
  - [ ] Is the source of truth for every persisted lifecycle/risk/financial field explicitly documented?
  - [ ] If external reconciliation applies, is it performed before risk/scoring/side-effect decisions?
  - [ ] Are all multi-table or multi-row mutations wrapped in an explicit transaction?
  - [ ] For any concurrently written records, is concurrency control defined (locking/versioning/constraints)?
  - [ ] For any retried/replayed flows, are writes idempotent and enforced by constraints or guards?
  - [ ] Are persistence failures surfaced (not swallowed) and do they fail the active operation?
  - [ ] Are migrations planned with forward + rollback behavior (or an explicit recovery plan)?
  - [ ] Can critical state be rebuilt (from external truth or append-only history), or is backup/restore explicitly defined?
  - [ ] Are orphan/stale local records transitioned out of active states deterministically?
  - [ ] Are retention windows and archival/deletion rules explicitly defined for critical persisted data?
  - [ ] If critical state is not rebuildable, is there an explicit backup cadence + retention window + restore procedure?
  - [ ] Is restore tested periodically (or as part of a deterministic gate) for any non-rebuildable critical state?

### environment
- Why it matters: Operator setup and service configuration must be reproducible.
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

## Summary

Use the pinned Langfuse Codex plugin for ordinary session traces, self-host Langfuse with durable data, and reuse 062 benchmark exports. During T003, the stock plugin omitted nested MCP completion events in the installed Codex version. The approved `0.4.3+appfoundation.1` pin adds parsing for that event and requires a user-owned loopback export profile. Verify actual Desktop and CLI hook behavior and dashboard capabilities. Evaluate native Codex OpenTelemetry for distinct missing signals and check for overlapping observations before enabling it.

## Internal Research

`docs/benchmark-execution.md` identifies `benchmark_execution.runner.export_persisted_attempt` and `benchmark_execution.langfuse_export.export_result` as the existing 062 export path, including verifier scores and local persisted results. Its pinned Harbor toolchain and control/variant profiles are the comparison baseline. The project currently does not establish that normal Desktop or CLI sessions export to a persistent local Langfuse project.

## External Research

[Langfuse Codex integration](https://langfuse.com/integrations/developer-tools/codex) documents a Stop hook, transcript-based traces, session grouping, upload tracking, tool details, and fail-open behavior. Its Desktop applicability must be proven live. [Langfuse Docker Compose](https://langfuse.com/self-hosting/deployment/docker-compose) documents local deployment and persistence requirements. [Codex OTel configuration source](https://github.com/openai/codex/blob/main/codex-rs/config/src/types.rs) exposes separate log, trace, and metrics exporters, with sensitive text opt-ins and restricted config ownership; verify the installed version and destination before relying on any signal.

## Architecture Strategy

The plugin owns ordinary turn collection and deduplication; 062 owns benchmark evidence and scores. A pinned self-hosted Langfuse deployment owns ingestion, durable storage, trace navigation, and a saved dashboard. Configure each runtime to the private endpoint with credentials stored outside the repo. Evaluate native OTel as an independent signal source only after a live coverage comparison and use distinct source labels and identifiers if enabled. Keep setup and integration code limited to seams stock components cannot provide.

## Architecture Diagram

```mermaid
flowchart LR
  C[Desktop and CLI Codex] --> P[Stock Langfuse plugin]
  P --> L[Self-hosted Langfuse and durable storage]
  H[Harbor control and variant] --> B[062 exporter and local bundles]
  B --> L
  O[Codex OTel, if distinct and verified] -.-> L
  L --> D[Saved dashboard and trace views]
```

## Expanded Design Notes

Pin compatible service and plugin versions and persist all backing services. Document readiness, restart, project access and retention, backup, and restore. Verify a known synthetic trace after restart and after restoring into a private test instance. Keep credentials outside the repo and verify the effective private endpoint before enabling each Desktop, CLI, Harbor or OTel exporter. Exercise missing and conflicting settings and an unavailable endpoint. Ordinary work must continue with a diagnostic and without an external export.

### Capture readiness checkpoint

After the private test project is ready, use fresh Desktop and CLI sessions with synthetic prompts and side-effect-free shell and MCP calls. Compare the completed turn IDs before and after resuming each session. Open both timelines in the private UI and record client and plugin versions, project and trace IDs, model and usage observations, and the two tool types with inputs and outcomes. Use only an isolated configuration with an explicitly verified private destination. If either client cannot deliver the minimum evidence with the stock plugin, prove a supported path for that client or return to planning. T003 must pass before dashboard work begins.

### Dashboard and acceptance evidence

Check one ordinary Speckit run before choosing the dashboard queries. Start with the pipeline run or step correlation ID, verify how it reaches the session trace, and document the join to the step name, duration and outcome. Use the smallest existing metadata or workflow seam if a join is missing. Verify in the pinned Langfuse UI that the owner can find the trace from the saved dashboard, using the saved view and trace search if necessary. Reopen both after restart and verify the same data. Compare native OTel with the stock path against specific missing fields. Keep unavailable fields explicit and label model latency and reasoning tokens separately from internal thinking time.

The final gate runs `.speckit/acceptance-tests/story-1.py` through `story-3.py`. Each suite asserts the live behavior for its story using current session, dashboard, trace and run IDs. Reuse live test helpers where possible. Missing configuration, stale evidence, empty results or skipped checks cannot pass. Acceptance notes retain the IDs and observed results without credentials. For Harbor, generate a fresh pair from the matched preinstalled 062 profiles, match the published timing and verifier scores against both local bundles, and verify repeated export preserves counts.

## Design Slices

### Slice PL-01 - Durable private destination
- Estimate: high
- Implementation Directive: Pin and document private Langfuse with durable services, external credentials, explicit destination checks, and verified restart and restore using a known trace.

### Slice PL-02 - Ordinary Codex capture
- Estimate: high
- Implementation Directive: Prove new and resumed Desktop and CLI capture in the private project before dashboard work. Verify shell and MCP observations, available model and tool fields, fail-open behavior, destination identity, and exact turn counts in story-1.py. Verify a supported path for both required clients.
- Readiness finding: Plugin `0.4.3` omits nested MCP calls recorded as `McpToolCall` completion items. Treat [the upstream parser change](https://github.com/langfuse/codex-observability-plugin/pull/106) as a candidate and verify tool timing against the recorded start and end timestamps. A private replay proved same-trace input, output and timing with stable re-export IDs. Native OTel stored the MCP span under a different trace ID and lacked its input and output. Recheck a supported plugin build in live Desktop and CLI sessions before advancing past T003. See [story 1 evidence](acceptance-us1.md).

### Slice PL-03 - Dashboard and OTel coverage
- Estimate: high
- Implementation Directive: Provision a saved native dashboard and prove in story-2.py that history and drill-down survive restart. Join a real Speckit run and named slow or failed step to its trace, and compare native OTel coverage and totals against the plugin live.

### Slice PL-04 - 062 benchmark integration and acceptance
- Estimate: high
- Implementation Directive: Generate a real 062 Harbor control and variant from pinned preinstalled environments. In story-3.py, match both profile traces within one comparison run to their local bundles, timing and verifier scores. Check dashboard filtering and stable counts on re-export. Run all three live suites at closeout.

## Plan Completion Summary

Planning defines the client readiness checkpoint, private destination, persistent dashboard and live story checks. The checkpoint still requires a running private Langfuse project and real Desktop and CLI sessions.
