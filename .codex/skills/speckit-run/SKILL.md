---
name: speckit-run
description: Use when a user asks Codex to run the repository's speckit.run workflow for an existing feature or a new feature description.
metadata:
  short-description: Run the Speckit pipeline
---

# Speckit Run

Use this skill as the Codex-native entrypoint for the repo's `speckit.run` workflow.

## Dispatch

1. Read `.claude/commands/speckit.run.md` and run `uv run --no-sync python scripts/pipeline_driver.py "$ARGUMENTS" --json` once to resolve and dispatch the current phase.
2. If the result contains `direct_command`, execute that command's `.claude/commands/<command_id>.md` workflow yourself in this agent, using the returned feature ID, phase, and correlation ID. `direct_command_required` is an actionable handoff, not a reason to stop or ask the user to run the command. Use the phase's scaffold and validation helpers; do not launch a nested Codex runner.
3. For `/speckit.implement`, run the final task gate in the command workflow. It records `implementation_completed` after every required acceptance suite passes. For commands that finalize a runtime result or an analysis report, submit it with `uv run --no-sync python scripts/pipeline_driver.py --feature-id <feature_id> --phase <phase> --complete-command <correlation_id> --json` so the driver can validate the artifact and record the event.
4. After successful completion, invoke the driver again for the same feature without a phase override and execute the next returned route. Continue until the pipeline is complete, the requested scope is complete, or a real failure, approval gate, or missing human decision requires stopping. Report that condition accurately; never treat dispatch alone as completion.

## Notes

- `scripts/pipeline_driver.py` owns routing and phase completion. Dispatch each phase once; subsequent invocations are for consuming a finalized command result or advancing after completion, never blindly repeating a failed or mutating dispatch.
- For a new feature description, the driver scaffolds `spec.md` on `main` (no branch, no subrunner) and returns `next_phase: "specify"`. Author `spec.md` directly, then run `uv run --no-sync python scripts/pipeline_driver.py --feature-id <feature_id>` to validate it and emit `backlog_registered`.
- For new descriptions, complete the returned specify work, validate it through the driver, then continue the same phase loop. Inspect state before retrying any failed bootstrap; do not create duplicate scaffolds.
- Do not bypass the driver or create feature branches before `implement` unless the user explicitly requests a branch.
