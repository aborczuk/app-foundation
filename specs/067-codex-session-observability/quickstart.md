# Quickstart

## Deterministic Operator Runbook Notes

### Recovery Delta Validation Notes


<!-- speckit_implement_docs:entry_id=T001:runbook -->
- Pinned local Langfuse stack starts with durable volumes and loopback-only published ports.


<!-- speckit_implement_docs:entry_id=T002:runbook -->
- Verified one synthetic trace after restart and in a separate restored project; operator deployment and recovery guide is available.


<!-- speckit_implement_docs:entry_id=US1-T003:runbook -->
- Run `python scripts/pytest_guard.py run -- specs/067-codex-session-observability/.speckit/acceptance-tests/story-1.py` to verify US1.


<!-- speckit_implement_docs:entry_id=US2-T006:runbook -->
- Run `python scripts/pytest_guard.py run -- specs/067-codex-session-observability/.speckit/acceptance-tests/story-2.py` to verify US2.


<!-- speckit_implement_docs:entry_id=US3-T010:runbook -->
- Run `python scripts/pytest_guard.py run -- specs/067-codex-session-observability/.speckit/acceptance-tests/story-3.py` to verify US3.


<!-- speckit_implement_docs:entry_id=T013:runbook -->
- Run all three feature-local acceptance suites against the retained private project evidence. See acceptance-final.md for trace and dashboard IDs.

## Decision Log

<!-- speckit_implement_docs:entry_id=T001:decision_log -->
- Use pinned self-hosted images and operator-provided secrets for the private deployment; T001 validated with Docker Compose and live health.

<!-- speckit_implement_docs:entry_id=T002:decision_log -->
- Back up the stopped stack as one consistent set of volumes and preserve its secrets separately; restored copy retained the same observation.

<!-- speckit_implement_docs:entry_id=US1-T003:decision_log -->
- Closed T003, T004, T005 using shared QA result offline-qa-t003-20261201T153442Z.

<!-- speckit_implement_docs:entry_id=US2-T006:decision_log -->
- Closed T006, T007, T008, T009 using shared QA result offline-qa-t006-20261201T194050Z.


<!-- speckit_implement_docs:entry_id=US3-T010:decision_log -->
- Closed T010, T011, T012 using shared QA result offline-qa-t010-20261201T200319Z.


<!-- speckit_implement_docs:entry_id=T013:decision_log -->
- The combined live acceptance passed 10 checks with zero skips. See acceptance-final.md for the restart, capture, and replay evidence.

## Open a benchmark comparison

Run the 062 benchmark for both profiles with the same `--task`, `--output-dir`, and `--run-id`. For private ingestion, use `--export-langfuse` and set `LANGFUSE_BASE_URL` and `LANGFUSE_PRIVATE_BASE_URL` to the same loopback address. Load the project’s keys from the untracked local configuration. Node and the built private Codex tracing bundle supply tool timing. From an installed package, set `LANGFUSE_CODEX_BUNDLE` to the generated `dist/index.mjs` if the checkout-relative bundle is unavailable.

```sh
uv run --no-sync python -m benchmark_execution.comparison \
  --output-dir "$BENCHMARK_OUTPUT" --run-id "$RUN_ID" --task price-total \
  --control baseline --variant foundation \
  --project-url http://127.0.0.1:3000/project/codex-sessions
```

Open the printed HTML path for side-by-side results. In Langfuse, select `harbor-benchmark` in the environment filter and use a `benchmark-profile:*` tag to find one profile. Open the `benchmark.task` observation for the captured prompt and response, and select a tool observation for its captured arguments and result. Each saved benchmark attempt keeps a local delivery receipt so retries send only the batches still awaiting acceptance. The [live acceptance evidence](acceptance-us3.md) includes both trace links and the exact saved comparison path.
