# Tasks: Self-Hosted Codex Session Observability

**Input**: specs/067-codex-session-observability/spec.md and plan.md
**Prerequisites**: Complete phases in order. T003 must pass for both clients before dashboard work. T004, T008 and T011 replace the story suites run by the implementation gate. Each suite must query the live private project with IDs from the current acceptance run and fail on missing configuration, stale or missing evidence, or empty results. Store observed IDs and outcomes in the acceptance notes.

## Phase 1: Setup

- [X] T001 Pin and configure self-hosted Langfuse services and durable volumes in `config/langfuse/docker-compose.yml`.
- [X] T002 In `docs/codex-session-observability.md`, document readiness, private endpoint, credentials, project access, retention, and backup and restore for T001. Verify the same synthetic trace after restart and in the private restore target.

## Phase 2: User Story 1 - Inspect everyday Codex sessions (P1)

**Goal**: Capture ordinary Desktop and CLI sessions with full available source detail.
**Independent Test**: Run real Desktop and CLI turns with shell and MCP calls, resume them, and inspect the self-hosted UI.
**Acceptance Criteria**: Both clients deliver traces. The live project retains available inputs, outputs, model details, timing and subagent activity. Resume adds only new turns. Export failure is diagnosable and nonblocking. Record unsupported source fields with the observed evidence.

- [X] T003 [US1] After T001 and T002, run the capture readiness checkpoint with isolated Desktop and CLI sessions using synthetic input, shell and MCP. Record versions, effective endpoint, session and trace IDs, model and tool observations and exact turn counts before and after resume in `acceptance-us1.md`. Verify a supported path for both clients before closing this task. Document activation in `docs/codex-session-observability.md`.
- [X] T004 [US1] Replace `.speckit/acceptance-tests/story-1.py` with live assertions for both clients. Query each known trace for model, usage, prompt/response and shell/MCP observations. Assert exact turn IDs and counts after resume. Check unreachable, absent and conflicting destinations produce diagnostics while turns complete and no external export occurs. Verify available source fields using the documented coverage matrix.
- [X] T005 [US1] Record the successful live story-1 run, field coverage and referenced private traces in `specs/067-codex-session-observability/acceptance-us1.md` after T003 and T004.

## Phase 3: User Story 2 - Reopen the dashboard and diagnose a workflow (P2)

**Goal**: Retain a saved dashboard and drill down into persistent sessions and slow workflow steps.
**Independent Test**: Capture a Speckit run, inspect the dashboard and trace, restart the service, and reopen both.
**Acceptance Criteria**: Session history, duration, usage and tool outcomes are filterable; workflow timing and missing data are clear; model latency and reasoning tokens are not labeled internal thinking time.

- [X] T006 [US2] After T003 through T005, capture an ordinary Speckit run with a known slow or failed step. Verify the run identifier that links the trace to the step name, duration and outcome. Use that evidence to provision `config/langfuse/dashboard.json` with persisted history, timing, usage, tool outcomes, source filters and a verified route to the trace.
- [X] T007 [US2] Compare live native Codex OTel and plugin signals for the same workflow. Document correlation and coverage in `docs/codex-session-observability.md`. If enabling OTel, verify its effective private destination, refusal of missing or conflicting destinations, and stable counts for shared observations.
- [X] T008 [US2] Replace `.speckit/acceptance-tests/story-2.py` with live assertions for a saved dashboard, recent and historical data, filters, and the trace containing the known Speckit step. Verify the step identifier, duration and outcome, then restart and recheck the same saved dashboard and trace IDs. Exercise the operator's navigation path in the actual UI.
- [X] T009 [US2] Record the successful live story-2 run, the UI navigation path and the observed pre- and post-restart IDs in `specs/067-codex-session-observability/acceptance-us2.md` after T006 through T008.

## Phase 4: User Story 3 - Compare a Harbor control and variant (P3)

**Goal**: Inspect benchmark runs, timing and verifier outcomes alongside ordinary traces.
**Independent Test**: Run a real 062 Harbor control and variant with pinned preinstalled environments and inspect profiles and scores in the private project.
**Acceptance Criteria**: A saved side-by-side comparison shows the control and variant with available model-call and tool-call timings, token totals, trace links and verifier outcomes; unavailable measurements are identified. Local 062 bundles persist, and filters and totals do not count duplicate observations.

- [X] T010 [US3] Integrate 062 run and profile identities and verifier scores with the private project in `src/benchmark_execution/langfuse_export.py`. Reuse existing persisted bundles and verify effective private routing and refusal of missing or conflicting destinations.
- [X] T011 [US3] Replace `.speckit/acceptance-tests/story-3.py` with live assertions for one fresh 062 comparison run in matched pinned preinstalled environments. Require distinct control and variant traces for that run in the same project and a saved side-by-side comparison with available model-call and tool-call timings, token totals and trace links. Match setup and execution durations and linked verifier results to both local bundles, then verify profile and origin filters and stable counts on repeated export. Identify unavailable measurements explicitly.
- [X] T012 [US3] Record the successful live story-3 run, comparison run ID, both profile trace IDs and bundle paths, timings, and linked scores in `specs/067-codex-session-observability/acceptance-us3.md` after T010 and T011.

## Phase 5: Final acceptance

- [ ] T013 After T005, T009 and T012, run all three feature-local suites against the private project and require a live pass for every story with zero skips. Record the run, trace and dashboard IDs, private destination, restart result and coverage gaps in `specs/067-codex-session-observability/acceptance-final.md`. Keep the private evidence available for the implementation closeout gate to rerun the suites after T013 closes.
