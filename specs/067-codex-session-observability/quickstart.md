# Quickstart

## Deterministic Operator Runbook Notes

### Recovery Delta Validation Notes


<!-- speckit_implement_docs:entry_id=T001:runbook -->
- Pinned local Langfuse stack starts with durable volumes and loopback-only published ports.


<!-- speckit_implement_docs:entry_id=T002:runbook -->
- Verified one synthetic trace after restart and in a separate restored project; operator deployment and recovery guide is available.

## Decision Log

<!-- speckit_implement_docs:entry_id=T001:decision_log -->
- Use pinned self-hosted images and operator-provided secrets for the private deployment; T001 validated with Docker Compose and live health.

<!-- speckit_implement_docs:entry_id=T002:decision_log -->
- Back up the stopped stack as one consistent set of volumes and preserve its secrets separately; restored copy retained the same observation.
