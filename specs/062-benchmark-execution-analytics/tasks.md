# Tasks: Benchmark Execution and Analytics

**Input**: `spec.md`, `spec.json`, and `plan.md`; design slices PL-01 through PL-07.
**Verification**: Write focused contract tests before each implementation seam and include live backend verification; simulations alone do not establish integration success.

## Phase 1: Setup and foundational contracts

- [X] T001 Inventory installed Harbor, Codex, dataset and telemetry capabilities, pin compatible integration dependencies, and record verified interfaces and gaps in `specs/062-benchmark-execution-analytics/capabilities.md` and `pyproject.toml` (PL-01).
- [X] T002 Define validated task identity, configuration and result models with explicit unknown usage and versioned seven-field bundles in `src/benchmark_execution/models.py` and `tests/benchmark_execution/test_benchmark_models.py` (PL-03; depends on T001).
- [X] T003 Define validated baseline, foundation, ablation and experimental profiles with secrets excluded from persisted configuration in `src/benchmark_execution/config.py` and `tests/benchmark_execution/test_config.py` (PL-02; depends on T002).

## Phase 2: User Story 1 - Execute Repeatable Benchmarks (Priority: P1)

**Goal**: Run identical selected tasks with configuration-driven variants and preserve isolated results.

**Independent Test**: Run the same user-provided Harbor task with a live model under baseline, foundation and a configuration-only ablation, then verify isolated outputs, effective profile settings and results against Harbor's verifier artifacts.

### Acceptance Criteria

- Harbor receives model, reasoning, task, timeout, verifier and bounded concurrency; profiles change the actual container setup without code edits.
- Every task, including timeout and failure, has a unique identity and local bundle; concurrent tasks do not leak state or overwrite results.
- Live Docker/Harbor checks confirm all three profiles execute the same user-provided task, the ablation changes the selected component, and parallel isolation, failure and timeout handling work.

- [X] T004 [US1] Map validated task selections and profiles to the pinned Harbor agent and execution settings in `src/benchmark_execution/harbor_adapter.py` and `tests/benchmark_execution/test_harbor_adapter.py` (PL-02; depends on T001-T003).
- [X] T005 [US1] Implement bounded batch orchestration and task-scoped paths with cancellation and timeout handling in `src/benchmark_execution/runner.py` and `tests/benchmark_execution/test_runner.py` (PL-02; depends on T004).
- [X] T006 [US1] Collect authoritative Harbor verifier outcomes and persist atomic per-task bundles for success, failure and timeout in `src/benchmark_execution/results.py` and `tests/benchmark_execution/test_results.py` (PL-03; depends on T002 and T005).
- [X] T007 [US1] Provide configuration-driven invocation and reproducible profile examples in `scripts/benchmark_run.py` and `config/benchmark_profiles.example.yaml` (PL-02; depends on T003-T006).
- [X] T008 [US1] Verify a user-provided Harbor task with a live model in Docker across baseline, foundation and a configuration-only ablation, plus parallel isolation, failure and timeout handling in `tests/integration/benchmark_execution/test_harbor_live.py` (PL-07; depends on T007).

## Phase 3: User Story 2 - Correlated Execution Instrumentation (Priority: P2)

**Goal**: Correlate supported execution events and usage with each task and expose gaps honestly.

**Independent Test**: Execute one real instrumented task and inspect its shared trace identity, event provenance and available usage.

### Acceptance Criteria

- Supported process boundaries propagate the task trace context and record timing, status, retry and available attribution.
- Model, tool, phase and startup signal coverage is inventoried against real sources; missing values remain unknown and unsupported sources are reported.
- Instrumentation is verified through real execution and local bundle totals do not double count nested observations.

- [X] T009 [US2] Create task-root OpenTelemetry context and child-process propagation with shutdown handling in `src/benchmark_execution/telemetry.py` and `tests/benchmark_execution/test_telemetry.py` (PL-04; depends on T001-T002).
- [X] T010 [US2] Instrument SpecKit phase dispatch and completion using the task context in `scripts/pipeline_driver.py` and `tests/test_pipeline_driver.py` (PL-04; depends on T009).
- [X] T011 [US2] Instrument the edit workflow's validation command boundary in `scripts/edit_code.py` and `tests/benchmark_execution/test_workflow_events.py` (PL-04; depends on T009).
- [X] T012 [US2] Adapt available Semble, read-code, CodeGraph and LSP signals to correlated events and document unsupported boundaries in `src/benchmark_execution/tool_events.py` and `tests/benchmark_execution/test_tool_events.py` (PL-04; depends on T001 and T009).
- [X] T013 [US2] Parse supported Codex model and tool usage sources with provenance, unknown values and non-duplicating aggregation in `src/benchmark_execution/usage.py` and `tests/benchmark_execution/test_usage.py` (PL-05; depends on T001, T002 and T009).
- [X] T014 [US2] Join timing, usage, tool, retry and failure summaries into the task bundle in `src/benchmark_execution/results.py` and `tests/benchmark_execution/test_results.py` (PL-03, PL-05; depends on T006 and T009-T013).
- [X] T015 [US2] Instrument edit tracking events at the hook boundary in `scripts/hook_posttool_edit_validation.py` and `tests/benchmark_execution/test_edit_events.py` (PL-04; depends on T009).
- [X] T016 [US2] Instrument behavioral QA attempts at their owning runtime boundary in `scripts/speckit_behavioral_qa.py` and `tests/benchmark_execution/test_qa_events.py` (PL-04; depends on T009).
- [X] T017 [US2] Verify actual trace propagation and available instrumentation across a real task and subprocesses in `tests/integration/benchmark_execution/test_telemetry_live.py` (PL-07; depends on T008-T016).

## Phase 4: User Story 3 - Inspect and Compare in Langfuse (Priority: P3)

**Goal**: Export traces and link verifier outcomes for inspection and comparison without losing local results.

**Independent Test**: Export two real configuration runs to a configured Langfuse instance and inspect the linked outcomes and available comparisons.

### Acceptance Criteria

- Traces and verifier outcomes can be joined by task identity, and supported usage and timing attributes permit per-run and cross-configuration inspection.
- An unavailable or rejecting exporter is bounded, reported and never suppresses the local verifier outcome or bundle.
- Live Langfuse ingestion and lookup are verified independently of contract simulations.

- [X] T018 [US3] Configure version-compatible OTLP export and link verifier outcomes in `src/benchmark_execution/langfuse_export.py` and `tests/benchmark_execution/test_langfuse_export.py` (PL-06; depends on T006, T009 and T014).
- [X] T019 [US3] Preserve local results and report bounded export failures and secret-safe diagnostics in `src/benchmark_execution/runner.py` and `tests/benchmark_execution/test_runner.py` (PL-06; depends on T018).
- [X] T020 [US3] Verify actual Langfuse ingestion, outcome association and cross-configuration inspection in `tests/integration/benchmark_execution/test_langfuse_live.py` (PL-07; depends on T017-T019).
- [X] T021 [US3] Document prerequisites, credentials, reproducible run and comparison steps, coverage limits and failure recovery in `docs/benchmark-execution.md` (PL-07; depends on T008, T017 and T020).

## Dependencies & Execution Order

Complete foundational tasks before execution; establish real source capabilities before claiming telemetry coverage. User Story 2 builds on execution and User Story 3 builds on both. Live checks require configured services and credentials; unavailable backends are recorded as unverified, never mocked into a pass.
