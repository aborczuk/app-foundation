# Feature Specification: Self-Hosted Codex Session Observability

**Feature Branch**: `067-codex-session-observability`
**Created**: 2026-12-01
**Status**: Draft
**Input**: Capture everyday Codex sessions in a persistent, private Langfuse dashboard using stock integrations and reuse feature 062 for Harbor benchmark evidence.

## One-Line Purpose *(mandatory)*

A Codex operator inspects the history and detailed timing of everyday sessions and benchmark runs in a private observability workspace.

## Consumer & Context *(mandatory)*

The repository owner opens their self-hosted Langfuse project in a browser to diagnose Codex and Speckit work across Desktop, CLI, and Harbor.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Inspect everyday Codex sessions (Priority: P1)

The owner uses Desktop and CLI normally, then opens completed turns to see tool activity, model usage, timings, and failures.

**Why this priority**: Most work happens outside Harbor, and its full history is the primary deliverable.

**Independent Test**: Complete two turns in a Desktop chat and a CLI session, including a shell call, an MCP call, and observable tool output, then inspect the actual private Langfuse project.

**Acceptance Scenarios**:

1. **Given** an enabled Desktop or CLI runtime, **When** a session completes several turns and resumes, **Then** available turn data appears in the same Langfuse session without duplicating previously exported turns.
2. **Given** a turn with tool calls and model responses, **When** the owner opens its trace, **Then** the source exposes full available prompts, responses, attachments, tool inputs and outputs, outcomes, timing, model and usage fields, reasoning summaries, and subagent activity where available.
3. **Given** the destination is unavailable, **When** Codex finishes a turn, **Then** the turn completes and the operator can diagnose the export failure.

### User Story 2 - Reopen the dashboard and diagnose a workflow (Priority: P2)

The owner returns to a saved dashboard after new sessions and drills into a particular slow or failed run.

**Why this priority**: Durable navigation makes the traces useful across days and restarts.

**Independent Test**: Record a Speckit run, open its trace from the private project, restart the self-hosted service, and reopen the saved dashboard and trace without running Harbor.

**Acceptance Scenarios**:

1. **Given** previously captured and new sessions, **When** the owner reopens the saved dashboard, **Then** project history remains available over a selectable time window and trace details remain accessible.
2. **Given** a slow Speckit turn, **When** the owner inspects it, **Then** available model, tool, and named workflow timings identify where time was spent, with reasoning tokens and model latency labeled separately from internal thinking time.
3. **Given** the owner has a session or trace identifier, **When** they investigate it later, **Then** they can open the captured timeline and identify the failed or slow step.

### User Story 3 - Compare a Harbor control and variant (Priority: P3)

The owner compares benchmark control and variant side by side, including available model-call and tool-call timings, token usage, and verifier outcomes, alongside everyday sessions in the same private project.

**Why this priority**: The workflow should retain the evidence collected by 062.

**Independent Test**: Complete one real Harbor control and variant pair via 062, then verify both profiles and verifier scores in the saved project.

**Acceptance Scenarios**:

1. **Given** a pinned benchmark control and variant, **When** both runs finish, **Then** the private project exposes each profile, setup and execution duration where recorded, and its linked verifier result.
2. **Given** the project contains session and benchmark evidence, **When** the owner filters by origin and profile, **Then** each result is visible under the correct filter and overlapping data does not inflate dashboard totals.
3. **Given** a completed control and variant pair, **When** the owner opens the benchmark comparison, **Then** both runs are displayed side by side with their available model-call and tool-call timings, token totals, and links to their individual traces; unavailable measurements are explicitly identified.

### Functional Requirements

- **FR-001**: Provide a self-hosted Langfuse project with persistent storage and require an explicitly configured private telemetry destination for each enabled runtime.
- **FR-002**: Capture ordinary new and resumed sessions from both Desktop and CLI without a benchmark invocation. Prefer the stock Langfuse Codex plugin. Verify capture on each client before building the dashboard. If the plugin fails on either client, prove a supported capture path for that client before proceeding.
- **FR-003**: Retain the full trace detail emitted by the selected stock source. Preserve available session and turn identity, prompts, attachments, responses, tool names and inputs and outputs, timings, outcome, model, token counters, reasoning summaries, and subagent observations. Represent unavailable fields as unknown.
- **FR-004**: Provide a saved dashboard with historical session and benchmark views, duration, token usage, and tool outcomes, and a documented way to open an individual trace. Verify persistence across service restart.
- **FR-005**: Use a stable run identifier to link a named slow or failed Speckit step, its timing and outcome, and the corresponding session trace. Reuse existing workflow evidence where it supplies that link. Check native Codex OpenTelemetry against live coverage gaps before adding collection code. Enable overlapping exporters only for distinct signals and verify totals remain accurate.
- **FR-006**: Reuse 062 for Harbor setup and execution comparison, run and profile identity, and verifier scores. Retain the local benchmark result and ensure project filters and totals count distinct observations.
- **FR-007**: Use stock upload tracking wherever the plugin supplies it. A resumed session must retain previously exported turn IDs and add only the newly completed turns.
- **FR-008**: Keep trace ingestion credentials outside the repository and acceptance evidence. Verify the effective private destination for every enabled exporter. An unavailable endpoint or missing or conflicting destination configuration must leave ordinary Codex work usable and report the export problem without sending traces to a fallback endpoint.
- **FR-009**: Document which client surfaces and tool types were verified, how to open a saved trace, and which recorded fields can explain model and workflow latency.

## Definition of Done

- Real Desktop and CLI turns appear in the actual self-hosted Langfuse UI with their available tool and model details.
- The operator can reopen the dashboard and a representative trace after service restart, identify the slow or failed Speckit step, and verify that resumed turns are not counted twice.
- A live 062 Harbor control and variant show the distinct profiles and linked verifier outcomes in the same project.
- The saved benchmark comparison shows the control and variant side by side with available model and tool timings and token totals, and links to both traces.
- All three feature-local story suites pass against live evidence from the private project. Missing or skipped live checks leave acceptance incomplete.
- Acceptance evidence identifies the verified destination, trace IDs, and any coverage gaps, without including secrets.
