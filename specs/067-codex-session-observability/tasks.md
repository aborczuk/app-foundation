# Tasks: Self-Hosted Codex Session Observability

**Input**: specs/067-codex-session-observability/spec.md and plan.md
**Prerequisites**: Complete phases in order and preserve actual acceptance evidence.

## Phase 1: Setup

- [ ] T001 Pin and configure self-hosted Langfuse services and durable volumes in `config/langfuse/docker-compose.yml`.
- [ ] T002 Document private endpoint, secrets, initialization, restart and backup in `docs/codex-session-observability.md`; verify ingestion survives restart.

## Phase 2: User Story 1 - Inspect everyday Codex sessions (P1)

**Goal**: Capture ordinary Desktop and CLI sessions with full available source detail.
**Independent Test**: Run real Desktop and CLI turns with shell and MCP calls, resume them, and inspect the self-hosted UI.
**Acceptance Criteria**: Available inputs, outputs, model details, timing and subagent activity are retained; resumed turns are not duplicated; exporter failure is diagnosable and nonblocking; unsupported fields or surfaces are identified.

- [ ] T003 [US1] Configure and document stock Langfuse Codex plugin activation and private destination for Desktop and CLI in `docs/codex-session-observability.md`.
- [ ] T004 [US1] Add live plugin coverage and destination verification for new and resumed sessions in `tests/integration/test_codex_session_observability.py`, including fail-open and deduplication.
- [ ] T005 [US1] Record real Desktop and CLI story acceptance and coverage gaps in `specs/067-codex-session-observability/acceptance-us1.md` after T003 and T004.

## Phase 3: User Story 2 - Reopen the dashboard and diagnose a workflow (P2)

**Goal**: Retain a saved dashboard and drill down into persistent sessions and slow workflow steps.
**Independent Test**: Capture a Speckit run, inspect the dashboard and trace, restart the service, and reopen both.
**Acceptance Criteria**: Session history, duration, usage and tool outcomes are filterable; workflow timing and missing data are clear; model latency and reasoning tokens are not labeled internal thinking time.

- [ ] T006 [US2] Define and provision a saved Langfuse dashboard for history, timing, usage, outcomes and trace navigation in `config/langfuse/dashboard.json`.
- [ ] T007 [US2] Compare native Codex OTel and plugin signal coverage and document distinct exporters and correlation limits in `docs/codex-session-observability.md`; avoid duplicate totals.
- [ ] T008 [US2] Add live dashboard persistence and Speckit trace navigation verification in `tests/integration/test_codex_observability_dashboard.py`.
- [ ] T009 [US2] Record real story acceptance for dashboard restart and timing drill-down in `specs/067-codex-session-observability/acceptance-us2.md` after T006 through T008.

## Phase 4: User Story 3 - Compare a Harbor control and variant (P3)

**Goal**: Inspect benchmark runs, timing and verifier outcomes alongside ordinary traces.
**Independent Test**: Run a real 062 Harbor control and variant with pinned preinstalled environments and inspect profiles and scores in the private project.
**Acceptance Criteria**: Runs and verifier outcomes remain distinguishable, local 062 bundles persist, and filters and totals do not count duplicate observations.

- [ ] T010 [US3] Integrate 062 run and profile identities and verifier scores with the private project in `src/benchmark_execution/langfuse_export.py`, reusing existing persisted bundles.
- [ ] T011 [US3] Add live control-versus-variant dashboard and verifier verification in `tests/integration/test_codex_benchmark_dashboard.py` using the existing 062 benchmark path.
- [ ] T012 [US3] Record real Harbor comparison and story acceptance in `specs/067-codex-session-observability/acceptance-us3.md` after T010 and T011.

## Phase 5: Final acceptance

- [ ] T013 Verify all stories together, saved dashboard restart, trace IDs, exporter destination and coverage gaps in `specs/067-codex-session-observability/acceptance-final.md` after T005, T009 and T012.
