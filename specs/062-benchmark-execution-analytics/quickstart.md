# Quickstart

## Deterministic Operator Runbook Notes

### Recovery Delta Validation Notes


<!-- speckit_implement_docs:entry_id=T001:runbook -->
- Install Harbor 0.27.0 as a separate uv tool; install the benchmark extra with uv sync --locked --extra benchmark. See capabilities.md for the pinned dataset revision and readiness checks.


<!-- speckit_implement_docs:entry_id=T002:runbook -->
- Read local version 1 bundles through BenchmarkResult.model_validate_json. Null usage fields are unavailable measurements. Numeric zero is a measured value.


<!-- speckit_implement_docs:entry_id=T003:runbook -->
- Profiles select named instructions, skills, stdio MCP servers, and Codex runtime components. Keep credentials in the runtime environment and use a foundation profile as the base for ablations and experiments.


<!-- speckit_implement_docs:entry_id=T004:runbook -->
- Select original Harbor task directories with task.toml. Resolve component input paths relative to the profile catalog and keep task images and verifier scripts in their publisher-owned directories.


<!-- speckit_implement_docs:entry_id=T005:runbook -->
- The runner reserves the run and profile directory once, launches one Harbor job per task, and writes each launcher log beside its task config. Agent and verifier timeouts are independent of the outer wall-clock bound.


<!-- speckit_implement_docs:entry_id=T006:runbook -->
- Inspect result.json for the task bundle and harbor/trial for Harbor evidence. A binary verifier reward determines pass or fail even if the launcher reports an error. Missing rewards can indicate timeout, error or unknown.


<!-- speckit_implement_docs:entry_id=T007:runbook -->
- Install the benchmark extra and Harbor 0.27.0. Build one [pinned task image](../../docs/benchmark-execution.md#pinned-codex-toolchain) for both profiles. The example catalog sets `preinstalled_agent: true` to skip installation in every trial. Run `uv run --no-sync benchmark-run --config config/benchmark_profiles.example.yaml --profile baseline --task /path/to/task --output-dir /path/to/runs --run-id invoice-001`. Repeat with `--profile foundation` and the same run ID to include MCP servers, hooks, and the rest of the foundation configuration. Use `hooks-and-limits` for a comparison without MCP servers. Set the catalog's `runtime_root` to the prepared foundation checkout in the image. See [Foundation runtime in the task image](../../docs/benchmark-execution.md#foundation-runtime-in-the-task-image).


<!-- speckit_implement_docs:entry_id=T008:runbook -->
- Set HARBOR_LIVE_TASKS to one or more local Harbor task directories with an independently graded binary reward, and RUN_HARBOR_DOCKER=1 for Docker isolation, failure and timeout checks. Run the live Harbor integration test through pytest_guard with authorized Codex credentials. Use the same starting image, task and verifier for all three profiles, and inspect Harbor trial configs and Codex events for the component difference.


<!-- speckit_implement_docs:entry_id=T009:runbook -->
- The local benchmark runner owns one OpenTelemetry root per active task. The result bundle and the task-specific Harbor launcher and agent settings share its W3C trace ID. Inspect result.json and the TRACEPARENT value under agents in harbor-config.json. Live agent and tool inheritance is verified separately.


<!-- speckit_implement_docs:entry_id=T010:runbook -->
- Benchmark-enabled SpecKit dispatch and command-agent completion write timings and exit codes to benchmark-workflow.jsonl using the task trace parent. The local launcher places the file in the task attempt directory. The container agent is configured to use its Harbor agent log directory. Dry runs write no workflow events.


<!-- speckit_implement_docs:entry_id=T011:runbook -->
- Executed edit workflow validators append edit.validation timings and exit codes to benchmark-workflow.jsonl when the benchmark trace and artifact path are configured. Reused validation evidence produces no timing event. Command arguments, selectors and output stay out of the artifact.


<!-- speckit_implement_docs:entry_id=T012:runbook -->
- The Codex event adapter reads the isolated Harbor agent/codex.txt artifact. It joins completed Semble, CodeGraphContext and LSP MCP calls and shell commands to the task trace. Single standard read-code CLI calls receive read-code attribution. Compound and unrecognized commands remain shell events. Arguments and tool output are excluded. Per-tool tokens, timestamps, backend warmup, retry linkage and unfinished calls are unavailable in this source.


<!-- speckit_implement_docs:entry_id=T013:runbook -->
- For each token field prefer Harbor agent_result totals and fill missing counters from complete sequential turns in Codex exec JSON. Cached input is included in input tokens. Harbor's cost_usd is a LiteLLM pricing estimate and has distinct provenance. Per-tool token allocation and provider billing amounts are unavailable.


<!-- speckit_implement_docs:entry_id=T014:runbook -->
- The task-local result.json joins Harbor verifier grades and completed trial intervals with model usage totals, Codex tool outcomes, and workflow timing from the host and agent artifacts. Workflow measurements must match the task trace. A QA retry is included only when the workflow recorded an explicit attempt above one. Missing measurements remain unknown.


<!-- speckit_implement_docs:entry_id=T015:runbook -->
- The post-edit hook writes edit.tracking timing and outcome to the task trace when the benchmark artifact is configured. It records the unique repo-local path count and exit status while keeping file paths, validator commands, and index work out of the measurement.


<!-- speckit_implement_docs:entry_id=T016:runbook -->
- The behavioral QA CLI records qa.attempt duration, verdict, exit code and the explicit positive attempt number supplied in its payload. Attempts greater than one appear as retries in the benchmark bundle. QA payload contents, test output and file names stay out of the workflow artifact.


<!-- speckit_implement_docs:entry_id=T017:runbook -->
- To check live trace propagation, set HARBOR_TELEMETRY_TASK to a local Harbor task with an installed foundation and a probe that runs the real edit tracking hook, edit_code validate, and two behavioral QA attempts. Make the instruction request native Semble, a bounded read-code window and a shell command. Run tests/integration/benchmark_execution/test_telemetry_live.py through pytest_guard with the local Docker and Codex credentials. Inspect the task result.json and Harbor agent benchmark-workflow.jsonl for the shared trace.


<!-- speckit_implement_docs:entry_id=T018:runbook -->
- Langfuse v4 accepts OTLP/HTTP JSON with ingestion header version 4 at /api/public/otel/v1/traces. Send verifier status and numeric rewards to /api/public/scores with the same trace ID. Batch HTTP 202 means accepted for ingestion. HTTP 207 means at least one score was rejected. Use an explicit base URL and project keys.


<!-- speckit_implement_docs:entry_id=T019:runbook -->
- Add --export-langfuse to opt in after local persistence. Each result reports an export status and the isolated exporter has an eight-second deadline. The local benchmark outcome and saved bytes survive exporter failures.


<!-- speckit_implement_docs:entry_id=T020:runbook -->
- Set HARBOR_LANGFUSE_TASK to the local Harbor task to run the live two-profile comparison. The guarded live check submits standard CLI traces and verifies session grouping, propagated IDs, lifecycle timings, usage and verifier scores against saved trial evidence.


<!-- speckit_implement_docs:entry_id=T021:runbook -->
- Use docs/benchmark-execution.md for the local Harbor task layout, profile comparison commands, trace lookup, export failure recovery, and interpretation of the saved timing and token data.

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

<!-- speckit_implement_docs:entry_id=T008:decision_log -->
- The same price calculator task passed under baseline, foundation and foundation-minus-semble using live gpt-6.2-sol. The full profile completed a native Semble search and the ablation retained CodeGraph and LSP. Both live checks passed in 246.75 seconds, including overlapping verifier trials and a five-second timeout. Harbor reported 424,901 input tokens including 362,624 cached and 1,563 output tokens across three samples. Codex setup took 43–47 seconds per trial, compared with 21–32 seconds for model execution. Docker BuildKit stalled on base-image metadata and the local cached-image build succeeded. QA offline-qa-t008-20261130T020844Z.

<!-- speckit_implement_docs:entry_id=T009:decision_log -->
- Use an isolated SDK provider per batch and finalize it after the task group exits, including cancellation. A real Python subprocess joined the root and the Harbor Docker verifier regression passed in 12.84 seconds. QA offline-qa-t009-20261130T021709Z.

<!-- speckit_implement_docs:entry_id=T010:decision_log -->
- Record phase measurements in a task-local artifact so the driver keeps its existing stdout contract. Real subprocess fixtures exercised successful and blocked phase results. QA offline-qa-t010-20261130T022453Z.

<!-- speckit_implement_docs:entry_id=T011:decision_log -->
- T011 passed offline-qa-t011-20261130T022908Z. A real validator subprocess verified success and failure timing as well as cache reuse without a duplicate event.

<!-- speckit_implement_docs:entry_id=T012:decision_log -->
- T012 replayed actual T008 artifacts and observed a completed native Semble search and a failed read-code invocation on the foundation profile. CodeGraphContext and LSP event parsing has contract coverage and live calls remain part of T017. QA offline-qa-t012-20261130T023248Z.

<!-- speckit_implement_docs:entry_id=T013:decision_log -->
- T013 replay matched the Harbor and Codex token counters exactly for all three T008 profiles. Harbor pricing estimates were USD 0.02577 for baseline, USD 0.09145 for foundation and USD 0.05923 without Semble in one sample each. QA offline-qa-t013-20261130T023740Z.

<!-- speckit_implement_docs:entry_id=T014:decision_log -->
- Replayed all three live T008 trial artifacts through the bundle collector and recovered the original rewards, token counts, four Harbor timings each, and 8, 10, and 6 tool calls. The regression also covers invalid trace records and explicit QA retries. QA passed in offline-qa-t014-20261130T143838Z.

<!-- speckit_implement_docs:entry_id=T015:decision_log -->
- Verified hook stdin, real state persistence, the existing filesystem failure path, and bundle attribution in child processes. QA passed in offline-qa-t015-20261130T144049Z.

<!-- speckit_implement_docs:entry_id=T016:decision_log -->
- Ran real behavioral QA subprocesses with failing and passing pytest checks and verified the first failure and second retry in one result bundle. QA passed in offline-qa-t016-20261130T144448Z.

<!-- speckit_implement_docs:entry_id=T017:decision_log -->
- The real Docker/Codex invoice run passed in 175.20 seconds. Harbor reported 81.44 seconds of agent setup and 86.26 seconds of execution. The result correlated edit tracking, actual validation and failed then passing QA with the Harbor root and reward 1. Native Semble and CodeGraph calls and a successful read-code window were observed. No native LSP call was recorded. Harbor reported 457,110 input tokens including 432,896 cached and 1,744 output tokens. QA passed in offline-qa-t017-20261130T151410Z.

<!-- speckit_implement_docs:entry_id=T018:decision_log -->
- Encode the task root and only timestamped component observations. Record the authoritative task token totals once on the timed Harbor agent interval. Leave individual tool duration and usage unknown when the source does not measure them. Offline contract QA passed under offline-qa-t018-20261130T152256Z. Live ingestion is checked in T020.

<!-- speckit_implement_docs:entry_id=T019:decision_log -->
- T019 validated blocked-worker timeout, environment isolation and preservation of the local bundle. Independent QA passed as offline-qa-t019-20261130T152732Z.

<!-- speckit_implement_docs:entry_id=T020:decision_log -->
- Live Langfuse 4.88.0 session live-langfuse-5e125424564a4760a4a5a85fd6c89f13 joined both Harbor trials with reward 1. Langfuse normalizes cached-token metadata to an integer. Corrected lookup assertions passed on the actual saved traces without repeating inference. Independent QA passed as offline-qa-t020-20261130T153750Z.

<!-- speckit_implement_docs:entry_id=T021:decision_log -->
- The operator guide records the custom-task acceptance scope, real Harbor and Langfuse checks, and the limits of measured telemetry. The targeted suite passed 60 tests with four opt-in live tests skipped. Independent QA passed in offline-qa-t021-20261130T154316Z.
