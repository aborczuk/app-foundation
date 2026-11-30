# Quickstart

## Deterministic Operator Runbook Notes

### Recovery Delta Validation Notes


<!-- speckit_implement_docs:entry_id=T001:runbook -->
- Install Harbor 0.27.0 as a separate uv tool; install the benchmark extra with uv sync --locked --extra benchmark. See capabilities.md for the pinned dataset revision and readiness checks.

## Decision Log

<!-- speckit_implement_docs:entry_id=T001:decision_log -->
- Pinned Harbor separately because its Rich range conflicts with app-foundation. Verified the OpenTelemetry 1.27.0 extra with CodeGraphContext, resolved a Docker/Codex job without executing it, and recorded the upstream SWE-bench Pro V2 revision and live verification gaps. Luna QA passed in offline-qa-t001-20261130T005617Z.
