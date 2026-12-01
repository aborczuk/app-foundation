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

## Decision Log

<!-- speckit_implement_docs:entry_id=T001:decision_log -->
- Use pinned self-hosted images and operator-provided secrets for the private deployment; T001 validated with Docker Compose and live health.

<!-- speckit_implement_docs:entry_id=T002:decision_log -->
- Back up the stopped stack as one consistent set of volumes and preserve its secrets separately; restored copy retained the same observation.

<!-- speckit_implement_docs:entry_id=US1-T003:decision_log -->
- Closed T003, T004, T005 using shared QA result offline-qa-t003-20261201T153442Z.

<!-- speckit_implement_docs:entry_id=US2-T006:decision_log -->
- Closed T006, T007, T008, T009 using shared QA result offline-qa-t006-20261201T194050Z.
