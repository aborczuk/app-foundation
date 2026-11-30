# Quickstart

## Deterministic Operator Runbook Notes

### Recovery Delta Validation Notes


<!-- speckit_implement_docs:entry_id=T001:runbook -->
- Install Harbor 0.27.0 as a separate uv tool; install the benchmark extra with uv sync --locked --extra benchmark. See capabilities.md for the pinned dataset revision and readiness checks.


<!-- speckit_implement_docs:entry_id=T002:runbook -->
- Read local version 1 bundles through BenchmarkResult.model_validate_json. Null usage fields are unavailable measurements. Numeric zero is a measured value.


<!-- speckit_implement_docs:entry_id=T003:runbook -->
- Profiles select named instruction, skill and stdio MCP components. Keep credentials in the runtime environment and use a foundation profile as the base for ablations and experiments.


<!-- speckit_implement_docs:entry_id=T004:runbook -->
- Select original Harbor task directories with task.toml. Resolve component input paths relative to the profile catalog and keep task images and verifier scripts in their publisher-owned directories.


<!-- speckit_implement_docs:entry_id=T005:runbook -->
- The runner reserves the run and profile directory once, launches one Harbor job per task, and writes each launcher log beside its task config. Agent and verifier timeouts are independent of the outer wall-clock bound.


<!-- speckit_implement_docs:entry_id=T006:runbook -->
- Inspect result.json for the task bundle and harbor/trial for Harbor evidence. A binary verifier reward determines pass or fail even if the launcher reports an error. Missing rewards can indicate timeout, error or unknown.


<!-- speckit_implement_docs:entry_id=T007:runbook -->
- Install the benchmark extra and Harbor 0.27.0, then run `uv run --no-sync python scripts/benchmark_run.py --config config/benchmark_profiles.example.yaml --profile baseline --task /path/to/task --output-dir /path/to/runs`. Repeat with the same task under the selected profile. The MCP examples expect the foundation runtime at /opt/app-foundation in the task image.

## Decision Log

<!-- speckit_implement_docs:entry_id=T001:decision_log -->
- Pinned Harbor separately because its Rich range conflicts with app-foundation. Verified the OpenTelemetry 1.27.0 extra with CodeGraphContext, resolved a Docker/Codex job without executing it, and recorded the upstream SWE-bench Pro V2 revision and live verification gaps. Luna QA passed in offline-qa-t001-20261130T005617Z.

<!-- speckit_implement_docs:entry_id=T002:decision_log -->
- Used immutable path-safe run identifiers, nonzero W3C trace IDs, typed verifier states and exact USD values to preserve the bundle contract. Readers reject unrecognized schema versions. Luna QA passed in offline-qa-t002-20261130T010343Z.

<!-- speckit_implement_docs:entry_id=T003:decision_log -->
- Validate subset and superset comparisons and suppress rejected configuration values in loader errors. QA offline-qa-t003-20261130T010838Z.

<!-- speckit_implement_docs:entry_id=T004:decision_log -->
- Harbor 0.27.0 accepted the three generated job configurations and the pinned Codex 0.171.0 agent settings in print-config. QA offline-qa-t004-20261130T011152Z.

<!-- speckit_implement_docs:entry_id=T005:decision_log -->
- Use profile-bounded local scheduling to isolate task subprocesses and their future trace context. Interrupt Harbor on cancellation and allow a cleanup grace period. QA offline-qa-t005-20261130T011503Z.

<!-- speckit_implement_docs:entry_id=T006:decision_log -->
- Publish complete bundles with atomic create and validate the task identity before writing; use null for unobserved token and cost values. QA offline-qa-t006-20261130T011804Z.

<!-- speckit_implement_docs:entry_id=T007:decision_log -->
- Run summaries print aggregate outcomes and the bundle directory. Each local bundle receives an SDK-assigned trace ID. The example variants were accepted by Harbor print-config. Full container execution and trace propagation have separate gates. QA offline-qa-t007-20261130T012131Z.
