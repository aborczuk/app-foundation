# Pipeline Driver Handoff (Feature 019)

## What Was Built

The deterministic pipeline driver stack is implemented and tested:

- `scripts/pipeline_driver.py`
- `scripts/pipeline_driver_contracts.py`
- `scripts/pipeline_driver_state.py`
- related tests in `tests/unit/test_pipeline_driver.py` and `tests/integration/test_pipeline_driver_feature_flow.py`
- governance/coverage checks wired via `scripts/validate_command_script_coverage.py` and `scripts/speckit_gate_status.py`
- research scaffold wiring and smoke test support for `speckit.research`

The core behavior now exists for:

- ledger-authoritative phase resolution
- mode-aware routing (`deterministic`, `generative`, `legacy`)
- canonical step envelope parsing (`exit_code` 0/1/2)
- runtime failure sidecars and drill-down support
- compact human status output contract
- compact research scaffold template (`research-template-compact.md`) for `speckit.research`

## Current Runtime State (Important)

The command system is mixed-mode: deterministic orchestration and validation remain driver-managed, while generative phases are either runner-owned or explicitly owned by the command agent.

- `.specify/command-manifest.yaml` currently has:
  - `deterministic`: `speckit.implement`, `speckit.run`, `speckit.specify`
  - `generative`: `speckit.estimate`, `speckit.plan`, `speckit.planreview`, `speckit.solution`, `speckit.tasking`
  - `legacy`: remaining commands without a migrated route
- `speckit.plan`, `speckit.tasking`, and `speckit.estimate` use `execution_owner: command_agent`; the driver returns the direct command for the calling agent to execute.

The command cutover is therefore intentionally mixed: deterministic gates still run through the driver, while command-agent-owned generative work executes in its command skill.

The `speckit-run` skill owns the continuation loop. A `direct_command_required`
result transfers execution to the current agent using the returned feature and
correlation ID. The `/speckit.implement` task gate runs final acceptance and
records `implementation_completed`. Continue from the ledger by invoking the
driver for the feature without a phase override.

When a command's finalize helper writes its runtime envelope under
`.speckit/runtime/<phase>/<correlation_id>.json`, submit it with the following command.

```text
uv run --no-sync python scripts/pipeline_driver.py --feature-id <feature_id> --phase <phase> --complete-command <correlation_id> --json
```

`pipeline_driver.main` calls `load_command_agent_completion` to check the envelope,
correlation ID, and feature directory, then reuses `validate_generated_artifact`
and `append_requested_pipeline_event`. Missing or invalid results stop progression;
repeated completion submissions reuse the existing ledger event. After success,
invoke the driver without a phase override and execute the next route. Continue
until completion, the requested scope boundary, or a real gate requiring human input.
Plan authoring remains generative in the current agent; `speckit_plan_step.finalize_plan`
validates and persists the result without launching a nested runner.
The plan finalizer prints a compact status and runtime result path; consumers read the
complete result from that file, rather than parsing its stdout as the handoff payload.
Tasking completion validates the feature's `tasks.md` before appending its event.

## Mode Semantics

- `deterministic`: command is driver-managed and should execute through explicit script route metadata.
- `generative`: command produces a handoff contract for artifact/template generation (LLM fill path).
- `legacy`: command is not migrated to driver routing and follows existing legacy flow.

Aliases are normalized in `pipeline_driver_contracts.py` (for example `script` -> `deterministic`, `llm` -> `generative`, `unmanaged` -> `legacy`).

## How To Run It Manually

From repo root:

```bash
# Dry-run: resolve phase/state only (no mutations)
.venv/bin/python scripts/pipeline_driver.py --feature-id 019 --phase plan --dry-run --json

# Execute route for a phase (uses routing metadata)
.venv/bin/python scripts/pipeline_driver.py --feature-id 019 --phase plan --json

# Optional breakpoint approval token
.venv/bin/python scripts/pipeline_driver.py --feature-id 019 --phase implement --approval-token "scope:secret" --json
```

## How To Wire It Into Commands (Post-Spec Agent Step)

1. Pick command(s) to migrate first (start with low-risk phase commands).
2. In `.specify/command-manifest.yaml`, add/confirm `driver` metadata for each migrated command:
   - `mode: deterministic` or `mode: generative`
   - deterministic routes need script path/timeout metadata
3. Update corresponding `.claude/commands/*.md` execution flow so it invokes the driver path (not duplicate legacy orchestration).
4. Keep non-migrated commands as explicit `legacy` until cutover is complete.
5. Run gates/tests:
   - `scripts/speckit_gate_status.py`
   - `scripts/validate_command_script_coverage.py`
   - unit/integration driver tests
6. Validate ledger/task consistency before close.
7. For research scaffold changes, run the smoke test:
   - `.specify/scripts/test_research.py feature_id=XYZ`
   - This checks the manifest template binding, the documented compact scaffold invocation, and the generated `research.md` section headers.

## Minimal Verification Checklist

```bash
.venv/bin/python scripts/task_ledger.py validate --file .speckit/task-ledger.jsonl
UV_CACHE_DIR=/tmp/uv-cache uv run pytest tests/unit/test_pipeline_driver.py tests/integration/test_pipeline_driver_feature_flow.py -q
```

If both pass and manifest modes are intentional, routing state is coherent.

## Operational Note

Feature 019 ledger reconciliation was performed to align `tasks.md` and `task-ledger.jsonl`. Keep task closure events and task checkmarks synchronized going forward to avoid audit drift.

For a live LLM smoke test, point `SPECKIT_HANDOFF_RUNNER` at `scripts/codex_handoff_runner.py`. That wrapper seeds a writable temporary `CODEX_HOME` from the local Codex auth files, calls `codex exec`, and writes the generated artifact back into the handoff path.

## Research Scaffold Note

The `speckit.research` command now uses the compact scaffold template at `.specify/templates/research-template-compact.md`.
That command doc also documents a local validation path:

```bash
.specify/scripts/test_research.py feature_id=XYZ
```

The smoke test verifies:

- manifest template binding for `speckit.research`
- compact scaffold invocation documented in `.claude/commands/speckit.research.md`
- required `research.md` section headers
