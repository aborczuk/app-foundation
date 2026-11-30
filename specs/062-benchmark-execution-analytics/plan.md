# Combined Plan - 062-benchmark-execution-analytics

_Feature: `062`_
_Source Spec: `spec.md`_
_Artifact: `plan.md`_

[This template documents every section the combined `speckit.plan` step may keep. `scripts/speckit_plan_step.py` prunes unused sections after triage so the emitted `plan.md` contains only the sections required by strategy.]

## Triage

- duplicate: false
- t_shirt_size: xl
- risk_level: high
- reason: Existing observability and performance work covers individual subsystems, not Harbor-based comparison and correlated end-to-end analytics.

## Strategy Contract

```json
{
  "domains": {
    "reasoning": {
      "api integration": "Harbor and Langfuse interfaces must be verified against installed versions.",
      "compute": "Container execution, timeouts and concurrency require isolation.",
      "data modeling": "Run identity, outcome, trace and usage records need a stable join contract.",
      "environment": "Local dependencies and credentials require explicit configuration.",
      "observability": "Cross-process traces and usage attribution are the core feature.",
      "resilience": "Export failures must not discard verifier results.",
      "security": "Credentials and benchmark isolation must protect the host and exported telemetry.",
      "testing": "Live Docker and external integration verification are required."
    },
    "relevant": [
      "api integration",
      "data modeling",
      "compute",
      "environment",
      "observability",
      "resilience",
      "testing",
      "security"
    ]
  },
  "risk": {
    "external_dependency_uncertainty": "high",
    "human_operator_dependency": "high",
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
    "strategy_reason": "The new operator surface spans independent processes and external services; explicitly plan boundaries, telemetry availability, isolation and live verification."
  },
  "triage": {
    "duplicate": false,
    "duplicate_matches": [],
    "duplicate_reason": "Existing observability and performance work covers individual subsystems, not Harbor-based comparison and correlated end-to-end analytics.",
    "risk_level": "high",
    "tshirt_size": "xl"
  }
}
```

## Internal Discovery

### Term: specification

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/039-autonomous-spec-pipeline-upgrade/spec.md`

### Term: benchmark

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/062-benchmark-execution-analytics/spec.md`

### Term: execution

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/023-deterministic-phase-orchestration/contracts/phase-execution-contract.md`

### Term: analytics

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/specs/062-benchmark-execution-analytics/spec.md`

### Term: framework

- matches: true
- exit_code: 0
- files:
  - `/Users/andreborczuk/app-foundation/.specify/scripts/python/update_agent_context.py`

## Relevant Domains

### api integration
- Why it matters: Harbor and Langfuse interfaces must be verified against installed versions.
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

### data modeling
- Why it matters: Run identity, outcome, trace and usage records need a stable join contract.
- Required checklist prompts:
  - [ ] Does every field have an explicit source of truth or owner?
  - [ ] Are nullable or optional fields explicitly justified?
  - [ ] Are finite-state fields represented with enums or constrained literals instead of free text?
  - [ ] Are derived fields clearly separated from authoritative stored fields?
  - [ ] Are money, price, quantity, and ratio values modeled with precision-safe types and explicit units?
  - [ ] Does this schema change define compatibility and migration expectations?
  - [ ] Are immutable identity fields separated from mutable operational fields?
  - [ ] Is validation performed at ingress/egress boundaries rather than deferred downstream?
  - [ ] Are mirrored or copied fields documented with reconciliation expectations?
  - [ ] Is this schema scoped to a clear purpose instead of acting as a catch-all model?
  - [ ] Are inbound API/tool/integration payloads validated by Pydantic (or an explicitly approved equivalent) before use?
  - [ ] Are persisted-record reads decoded/validated into a schema model before domain/service logic uses them?
  - [ ] Are outbound integration payloads produced from validated schema models rather than hand-built dicts?

### compute
- Why it matters: Container execution, timeouts and concurrency require isolation.
- Required checklist prompts:
  - [ ] Does the task have an explicit timeout?
  - [ ] Are all spawned tasks registered for graceful shutdown?
  - [ ] Is `await` used correctly for all async operations?
  - [ ] Does every task/process have a clear owner and shutdown path?
  - [ ] Are readiness, timeouts, and cancellation behavior explicit?
  - [ ] Is concurrency bounded (TaskGroup limits / queue limits / semaphore)?
  - [ ] Are background tasks tracked (no fire-and-forget)?
  - [ ] Is work idempotent or guarded for retries/replays?
  - [ ] Are crash/restart semantics defined for long-running workflows?
  - [ ] Are orphan tasks/processes prevented and detected?
  - [ ] Are CPU/memory limits (or equivalent) and concurrency caps explicitly defined?
  - [ ] Is there an explicit retry budget for failing tasks/workflows?
  - [ ] Is poison work handled (dead-letter, quarantine, or abort+alert) to prevent infinite loops?

### environment
- Why it matters: Local dependencies and credentials require explicit configuration.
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

### observability
- Why it matters: Cross-process traces and usage attribution are the core feature.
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

### resilience
- Why it matters: Export failures must not discard verifier results.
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
- Why it matters: Live Docker and external integration verification are required.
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
- Why it matters: Credentials and benchmark isolation must protect the host and exported telemetry.
- Required checklist prompts:
  - [ ] Does this pull a secret/token from an environment variable (not code, logs, or committed files)?
  - [ ] Is input validation applied to all untrusted data?
  - [ ] Do all inbound webhook endpoints require authentication (no unauthenticated triggers), and are required secrets/tokens sourced from environment variables (not code or logs)?
  - [ ] Does the error message hide internal system secrets and internals?
  - [ ] Are token scopes/IAM permissions explicitly justified (least privilege)?
  - [ ] Are dependencies scanned for known vulnerabilities where applicable?
  - [ ] For new trust boundaries/integrations/privileged capabilities, was a threat model performed and documented?
  - [ ] Are threat mitigations reflected in tests/checklists (not only in prose)?

## Summary

Build a local, configuration-driven Harbor adapter and result collector; correlate available execution telemetry with each isolated task, retain local results on export failure, and expose traces and verifier outcomes in Langfuse. Establish actual coverage and attribution limits with live verification before asserting complete measurement.

## Internal Research

The specification names three user stories and thirteen requirements. Feature 033 describes read-code JSONL observability, a narrower source to investigate for reuse, not an existing end-to-end benchmark solution. The pipeline driver owns SpecKit phase transitions; existing script and subprocess boundaries need explicit instrumentation inventory. Discovery did not establish an existing Harbor integration or prove that Codex, Semble, or LSP expose all requested measurements. Verify the installed Harbor and Codex versions and source capabilities before selecting adapter hooks.

## External Research

- Harbor supports benchmark execution with configurable agents and concurrency; its agent APIs have changed, so pin and verify the installed integration rather than assume current upstream APIs: https://github.com/harbor-framework/harbor and https://github.com/harbor-framework/harbor/blob/main/CHANGELOG.md.
- OTel context requires propagation across process boundaries: https://opentelemetry.io/docs/languages/python/propagation/.
- Langfuse documents OTLP/HTTP ingestion and version-specific configuration; verify the deployed version and score linkage: https://langfuse.com/faq/all/deprecated-api-migration.

## Architecture Strategy

Harbor owns task scheduling, container lifecycle, timeouts and verifier outcomes. A thin Python adapter maps validated profiles to Harbor and collects task artifacts; it must not duplicate scheduling or modify the host checkout. A task-scoped telemetry boundary propagates W3C context and records available sources. A local, versioned result bundle is authoritative for verifier outcome and export state; Langfuse is a downstream viewer. Separate configuration from secrets and keep telemetry opt-in and redacted. Do not claim a count or cost is zero when the underlying source is unavailable.

## Architecture Diagram

```mermaid
flowchart LR
  Profile --> Adapter --> Harbor --> Container
  Container -->|events and trace context| Collector
  Harbor -->|verifier outcome| Collector
  Collector --> LocalBundle
  Collector -->|OTLP and linked outcome| Langfuse
```

## Expanded Design Notes

- Identify a stable `(run_id, task_id, configuration_id, trace_id)` key and per-task directory; define timeout, failed verification and partial/missing telemetry explicitly. Protect credentials, source content and paths from accidental export.
- Profiles must change components through configuration; verify that each advertised ablation actually changes the container configuration and that the vanilla baseline has no foundation injection.
- Inventory every requested model/tool/phase signal against real supported runtime interfaces. Where a third-party process exposes no data, record unknown with provenance and raise a capability gap; do not fabricate spans, tokens, costs or cross-process context. The spec's full-attribution success criteria remain unproven until live evidence exists.
- Flush on orderly shutdown where possible; process termination can lose in-flight spans. Persist verifier and local bundle independently of exporter success; bound retries and report export state.
- Test contracts and verify the same user-provided Harbor task with a live model in Docker across baseline, foundation and a configuration-only ablation. Check verifier outcomes, parallel isolation, failure and timeout handling, and actual Langfuse ingestion and outcome lookup. Report unavailable services or credentials as unverified.

## Design Slices

### Slice PL-01 - Capability inventory and pinned integration
- Estimate: medium
- Implementation Directive: Inspect installed Harbor/Codex versions and actual dataset availability; document supported agent, verifier, telemetry, token and cost interfaces and limitations, and add reproducible dependency configuration.

### Slice PL-02 - Profiles and isolated execution
- Estimate: high
- Implementation Directive: Implement validated baseline, foundation, ablation and experimental profiles, map them to Harbor execution with bounded concurrency and timeout, and verify isolated container inputs and outputs.

### Slice PL-03 - Outcome and bundle contract
- Estimate: medium
- Implementation Directive: Define validated versioned per-task identity and seven-field output bundle, gather authoritative Harbor verifier outcomes including failure and timeout, and persist locally without overwriting other tasks.

### Slice PL-04 - Trace context and runtime instrumentation
- Estimate: high
- Implementation Directive: Implement task-root OTel context and propagation through supported process boundaries; instrument accessible phase, command, test, edit, QA, startup and verification seams, reusing existing events where practical, with explicit unsupported-signal coverage.

### Slice PL-05 - Usage and attribution
- Estimate: high
- Implementation Directive: Collect available model usage, costs, component timings, tool and retry events from supported sources; distinguish unknown from zero and prevent double counting across nested spans and processes.

### Slice PL-06 - Langfuse export and failure isolation
- Estimate: medium
- Implementation Directive: Export correlated traces and verifier outcome to the configured Langfuse version; bound failures, preserve local bundles, report export state and protect secrets and sensitive telemetry.

### Slice PL-07 - Live verification and operator guide
- Estimate: high
- Implementation Directive: Verify live Docker/Harbor execution of the same user-provided task across baseline, foundation and a configuration-only ablation. Verify parallel isolation, failure and timeout handling, and live Langfuse trace and outcome inspection. Document setup, commands, data coverage and unresolved limitations.

## Plan Completion Summary

XL/high-risk plan: seven slices separate runtime ownership, telemetry and live verification. Tasking must decompose each into coherent seams, preserve all FR-001 through FR-013, and retain capability discovery and honest live evidence as gates before claiming success.
