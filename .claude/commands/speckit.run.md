# /speckit.run

## User Input

```text
$ARGUMENTS
```

## Contract

Treat this command as the canonical trigger for deterministic phase orchestration.
If the request is a new feature description rather than an existing feature id, bootstrap the feature through specify requirements first
Examples:
- `speckit.run "create a universal backlog jsonl for all registered tasks"`
- `speckit.run --feature-id 028-universal-backlog`

1. Resolve feature scope and the current allowed phase from ledger-authoritative state.
2. Evaluate deterministic gates for the requested phase before any mutation.
3. Execute phase routing through the pipeline driver contract only.
4. For runner-owned generative routes, require runner-adapter execution. For command-agent-owned routes, execute the returned direct command workflow in the current agent with its feature ID, phase, and correlation ID. Treat `direct_command_required` as a handoff to execute, not a terminal failure.
5. Validate artifacts and contracts before any completion event append.
6. Emit success event and next-step handoff only after validation succeeds.
7. Once the command's finalize helper writes its runtime result or analysis saves `analysis.md`, submit it with `--feature-id <feature_id> --phase <phase> --complete-command <correlation_id> --json`. For `/speckit.implement`, run its final task gate. The gate records `implementation_completed` after acceptance passes, so resume directly from the ledger. After either completion path succeeds, call the driver without a phase override and continue until completion or an actual gate requires human input.

## Guidance

- Keep this command as a trigger contract, not a procedure script.
- Route phase execution through `scripts/pipeline_driver.py` and manifest-owned driver metadata.
- Allow direct reruns for current/earlier phases; block forward progression beyond latest allowed phase.
- Use the driver to submit artifact-based completion events and the implementation task gate to record `implementation_completed`. Both paths are idempotent.
- Return deterministic blocked/error payloads with explicit reason codes when validation or routing fails.

## Behavior rules

- Do not bypass the driver for phase execution.
- Do not emit completion events before validation.
- Do not encode ledger append procedures in this command document.
