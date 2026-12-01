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

Use the stock Langfuse Codex plugin for ordinary session traces, self-host Langfuse with durable data, and reuse 062 benchmark exports. Verify actual Desktop and CLI hook behavior and dashboard capabilities before adding minimal glue. Native Codex OpenTelemetry is evaluated for distinct missing signals; avoid double-counting overlapping observations.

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

Pin compatible service/plugin versions and persist all required backing services. Give operators a restart, backup, and connection check; avoid committing keys. Confirm no enabled exporter points to Langfuse Cloud. Exercise actual hook activation in fresh Desktop and CLI sessions, including resume, tool types, failures and unavailable exporter behavior. Mark unsupported fields or missing correlations unknown; model latency and reasoning tokens are not internal thinking-time measurements. Verify saved dashboard filtering, drill-down and persistence using actual project data. For Harbor, use matched preinstalled images, separate profile/run identities and linked verifier results, and retain 062 bundles. Do not claim end-to-end acceptance from mocked checks.

## Design Slices

### Slice PL-01 - Durable private destination
- Estimate: high
- Implementation Directive: Pin and document a local Langfuse deployment with persistent services, external credentials, destination checks, startup and restart verification; exercise a real ingestion and service restart.

### Slice PL-02 - Ordinary Codex capture
- Estimate: high
- Implementation Directive: Configure the native Langfuse plugin for CLI and Desktop where supported; verify new and resumed sessions, full available tool and model fields, subagents, failures, fail-open behavior, destination identity, and deduplication in the real project. Record unsupported client surfaces and fields explicitly.

### Slice PL-03 - Dashboard and OTel coverage
- Estimate: high
- Implementation Directive: Create a durable saved dashboard with history, timing, usage, tool outcomes, source filters and trace navigation; verify across restart. Compare native Codex OTel signals with plugin traces live and enable only distinct useful signals without inflating totals, recording correlation and ingestion limitations.

### Slice PL-04 - 062 benchmark integration and acceptance
- Estimate: high
- Implementation Directive: Reuse 062's pinned preinstalled Harbor control and variant runs, local result bundles and verifier scores, publishing distinct run and profile identities into the same project. Perform live story-level and final acceptance, including a comparison visible in the saved dashboard and recorded trace IDs.

## Plan Completion Summary

High-risk planning covers the private deployment, stock collection, coverage proof, persistent dashboard, and reuse of 062. Next review the plan and derive implementation tasks with live acceptance evidence; do not begin implementation in this run.
