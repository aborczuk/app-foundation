# Codex Agent Instructions for app-foundation

# Here are the critical principles:
## Human-First Decisions (NON-NEGOTIABLE)
- the human owner is the ultimate decision-maker
- ask targeted clarification when requirements are ambiguous
- do not assume engineer / architect / product-owner roles
- for destructive, security-sensitive, or hard-to-revert changes, propose a plan and wait for explicit approval
## I. Security First
## II. Reuse at Every Scale
## III. Spec and process-First (NON-NEGOTIABLE)
## IV. Test Driven Verification First (NON-NEGOTIABLE)
- Integration tests must not rely only on fake/mocked backends for critical runtime paths.
- For infrastructure-critical flows (for example `read-code`, vector index, and codegraph discovery), every mocked contract test must have at least one live-backend verification test.
- Do not label tests as integration if they only stub external/runtime dependencies; mark those as contract/simulation tests and keep live verification separate.
- For more details : 
- **Core Principles & 16 Domains**: [constitution.md](file:///Users/andreborczuk/app-foundation/constitution.md)
- **Command Definitions**: [.claude/commands/](file:///Users/andreborczuk/app-foundation/.claude/commands/)

## Audit Trail System
There are two event ledgers to track governance milestones and enforce state machine ordering.

- **Pipeline Ledger** (`.speckit/pipeline-ledger.jsonl`): Records feature-level phase transitions
- **Task Ledger** (`.speckit/task-ledger.jsonl`): Records task-scoped events

Each skill documents ledger usage in its own command file (`.claude/commands/speckit.*.md`).

### Ledger Access Pattern (All JSONL Audit Trails)

Never read `.speckit/*-ledger.jsonl` files directly. All access routes through script subcommands only:

- **Pipeline Ledger** (`.speckit/pipeline-ledger.jsonl`) — feature-level phase transitions:
  - **Check if a phase is complete**: `uv run python scripts/pipeline_ledger.py assert-phase-complete --feature-id <FEATURE_ID> --event <EVENT_NAME>`
  - **Record a phase event**: `uv run python scripts/pipeline_ledger.py append --feature-id <FEATURE_ID> --event <EVENT_NAME> --actor <ACTOR>`
  - **Validate ledger syntax**: `uv run python scripts/pipeline_ledger.py validate`
  - **Other queries**: Run `uv run python scripts/pipeline_ledger.py --help` to see all subcommands and valid event types.
- **Task Ledger** (`.speckit/task-ledger.jsonl`) — per-task execution events:
  - **Check if a task can start**: `uv run python scripts/task_ledger.py assert-can-start --file .speckit/task-ledger.jsonl --tasks-file <TASKS_FILE> --feature-id <FEATURE_ID> --task-id <TASK_ID> --actor <ACTOR>`
  - **Record a task event**: `uv run python scripts/task_ledger.py append --file .speckit/task-ledger.jsonl --feature-id <FEATURE_ID> --task-id <TASK_ID> --actor <ACTOR> --event <EVENT_NAME>`
  - **Validate ledger syntax**: `uv run python scripts/task_ledger.py validate --file .speckit/task-ledger.jsonl`
  - **Other queries**: Run `uv run python scripts/task_ledger.py --help` to see all subcommands and valid event types.

### Function docs
- Function docstrings or comments are mandatory for new or modified functions.
- Keep them short, specific, and colocated with the function they describe.
- Any code edit that changes behavior should add or update documentation explaining the function or work (eg quickstart.md), unless the change is trivially self-evident.

### Documentation docs
- When adding or rewriting backend/runtime documentation, make the process model explicit instead of implied.
- Name the exact runtime symbols that matter operationally:
  - client/session owner
  - server entrypoint
  - readiness gate
  - warmup function
  - model/backend wrapper
  - device or precision policy seam
- If the doc covers a warm backend, persistent server, model-serving path, or agent runtime behavior, start from:
  - [`docs/templates/runtime-backend-governance-template.md`](/Users/andreborczuk/app-foundation/docs/templates/runtime-backend-governance-template.md)
- Runtime docs must explicitly state:
  - active model name
  - device selection policy
  - precision policy
  - reuse boundary
  - startup/warmup checklist
  - expected cold-start shape
- Do not write runtime docs as architecture prose only; they must be usable as an operator and debugging reference.

## Technology choices
- all new code should be written in a codegraph acceptable language, preferring more common languages like python. No bash or other direct shell scripting languages

## Operational Bootstrap

### Codebase MCP Toolkit

1. **Semble** (`semble`) owns semantic search and related-code discovery. Start there for codebase research. The MCP launcher uses `.venv/bin/semble --content all` and preserves the cache at `.codegraphcontext/semble-cache`.
2. **CodeGraph** (`codegraph`) owns structural discovery and its SQLite index. The pinned binary serves MCP from the checkout and exposes `explore`, `search`, `callers`, `callees`, `impact`, and `status` with the `codegraph_` prefix.
3. **codebase-lsp** runs `uv run python -m mcp_codebase` from the checkout. Pyright powers `get_type` and `get_diagnostics`.
4. **Bounded reads** use `scripts/read_code.py window` and `scripts/read_markdown.py` for current source and documentation directly from disk.

1. Think Before Coding
Don't assume. Don't hide confusion. Surface tradeoffs.

Before implementing:

State your assumptions explicitly. If uncertain, ask.
If multiple interpretations exist, present them - don't pick silently.
If a simpler approach exists, say so. Push back when warranted.
If something is unclear, stop. Name what's confusing. Ask.
2. Simplicity First
Minimum code that solves the problem. Nothing speculative.

No features beyond what was asked.
No abstractions for single-use code.
No "flexibility" or "configurability" that wasn't requested.
No error handling for impossible scenarios.
If you write 200 lines and it could be 50, rewrite it.
Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

3. Goal-Driven Execution
Define success criteria. Loop until verified.

Transform tasks into verifiable goals:

"Add validation" → "Write tests for invalid inputs, then make them pass"
"Fix the bug" → "Write a test that reproduces it, then make it pass"
"Refactor X" → "Ensure tests pass before and after"
For multi-step tasks, state a brief plan:

1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

These guidelines are working if: fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

### Codebase Reading and Discovery

1. Use Semble `search(query, repo="/Users/andreborczuk/app-foundation", top_k=5, max_snippet_lines=10)` for a first anchor. Use `find_related(file_path, line, repo="/Users/andreborczuk/app-foundation", top_k=5, max_snippet_lines=10)` for related code.
2. Use CodeGraph for structural questions about the anchored symbol. The guarded CLI supports `read_code.py find name|pattern|variable <query>` and `read_code.py analyze callers|calls|impact <symbol>`. Run `uv run --no-sync python scripts/read_code.py analyze status` for the upstream index state.
3. Read the exact source with `uv run --no-sync python scripts/read_code.py window <file> <start> <end>`. Keep each window at 40 lines or fewer. For Markdown, use `scripts/read_markdown.py --headings <file>` or `scripts/read_markdown.py <file> "<exact heading>"`. Direct shell reads and broad text searches are denied by the repository hooks.
4. If Semble MCP is unavailable, use `uv run --no-sync python scripts/read_code.py context "<query>" --path <file>` or the Semble CLI with `SEMBLE_CACHE_LOCATION=.codegraphcontext/semble-cache`. Use `--next-candidate` or `--candidate-index N` to move through results. Request `--inline-body` after the bounded context call for the same query.
5. If CodeGraph reports pending files or is unavailable, use a bounded disk window for current content. CodeGraph reconciles edits itself, including edits made while disconnected. Installation and one-time initialization are documented in the [CodeGraph quickstart](specs/064-replace-cgc-codegraph/quickstart.md).

### Edit Efficiency

**Single-Owner Validation and Commit Lifecycle (Features 060 & 061)**:

| Responsibility | Canonical Owner | Execution Point & Rule |
|---|---|---|
| Edit tracking | `scripts/hook_posttool_edit_validation.py` + `scripts/workflow_evidence.py` | `PostToolUse` on `Edit|Write|MultiEdit|apply_patch`. Records changed paths under `.codegraphcontext/workflow-state/changed_paths.json`. Runs **zero** validators and **zero** discovery refreshes so multi-file intermediate edits are never blocked. |
| Optional intermediate validation | `scripts/edit_code.py validate` | Agent-invoked on demand. Runs `pytest_guard`, `ruff_guard`, `pyright_guard`, and `validate_python_docstrings` using content/config/lockfile/selector-bound evidence in `.codegraphcontext/workflow-state/evidence.json`. |
| Mandatory closeout validation & commit evidence | `scripts/edit_code.py sync` | Task closeout. Runs the same validation engine with **no skip bypasses** (`--skip-ruff` / `--skip-pyright` removed from `sync`), reuses valid evidence so unchanged states run each validator at most once, and emits commit evidence before `git commit`. |
| Discovery lifecycles | Semble and native CodeGraph | Semble owns its semantic cache. The upstream CodeGraph daemon owns its index, watcher, and catch-up. |
| Commit fallback safeguards | `.githooks/pre-commit` (`scripts/git_pre_commit_lint.py`) | Direct Git commits. Always active; skips duplicate `ruff` only when persisted evidence matches exact staged content and config. |
| Session bootstrap & sandbox isolation | `scripts/bootstrap_session.py`, `scripts/workflow_evidence.py:repo_local_tool_env` | Bootstrap prepares the repo-local UV cache. The subprocess environment helper isolates `HOME`, `XDG_*`, UV, and Semble caches under `.codegraphcontext/`. |

- Use `scripts/edit_code.py` to edit code in this repo:
```bash
uv run python scripts/edit_code.py validate --paths <touched-paths> --tests <pytest-selectors>
uv run python scripts/edit_code.py sync --paths <touched-paths> --tests <pytest-selectors> --commit-message "<coherent-edit-message>"
```
- Replace `<touched-paths>` with the files changed in the edit batch, and `<pytest-selectors>` with the minimal targeted tests for that batch.
- Read the exact seam once before editing.
- Work seam-by-seam: finish one seam before starting another.
- Default to the smallest coherent edit batch that keeps the seam clear: one file when practical, or a tightly related set of files that can be validated together.
- Prefer one high-quality seam read per active file (function/class level) and derive the full file edit plan from that snapshot.
- Apply one consolidated patch per file when possible instead of many tiny hunks.
- For multi-file work, prepare edits from initial seam reads, apply file-by-file, then run one targeted validation pass for the batch.
- Use `apply_patch` for small local edits.
- Use scripted transforms for repetitive mechanical edits across many files; do not hand-edit the same mechanical change file-by-file.
- Reread only on concrete signals: patch failure, failing tests/lint/LSP diagnostics, or explicit ambiguity from the diff.
- After each edit batch, run a validation loop before starting the next batch.
- Validation loop: targeted tests for the touched behavior via `uv run --no-sync python scripts/pytest_guard.py run -- <pytest args>`, codebase-lsp diagnostics for touched Python files, and `scripts/ruff_guard.py <python-paths>` when applicable.
- Guard I/O pattern for all new wrappers and validators:
  - accept narrow, structured inputs only; prefer explicit file paths, task ids, feature ids, or selectors over broad repo scans
  - print a compact summary first, then a bounded failure excerpt, and always provide a log or artifact path for the full output
  - never dump full success output by default
  - on failure, cap printed output and report how to retrieve the full artifact or raise the cap explicitly
  - prefer one-item-at-a-time or shortlist stepping for discovery-style outputs instead of full tables or long lists
  - if a wrapper emits a persisted artifact (log, payload, result), downstream steps should carry forward a compact decision summary and reread the full artifact only when it changed or a contradiction appears
- For task completion, use the unified handoff and closeout flow:
  ```bash
  uv run python scripts/edit_code.py sync --paths <paths> --tests <tests> --commit-message "<message>" --handoff --feature-id <FID> --task-id <TID>
  ```
- This unified command handles technical validation (tests/lint), behavioral QA (via `speckit_behavioral_qa.py`), ledger auditing, and GitHub syncing.
- Raw `ruff` CLI invocations are blocked by PreToolUse hook; use `edit_validate` or `scripts/ruff_guard.py`.
- Raw `pytest` and `pyright` CLI invocations are blocked by PreToolUse hook; use `edit_validate` / `edit_sync` flow (or `scripts/pytest_guard.py` where explicitly needed).
- Raw `git diff` CLI invocations are blocked by PreToolUse hook; use `python scripts/git_diff_guard.py [diff args]` for bounded diff inspection.
- Do not advance past an edit batch until its validation loop passes or the failure is understood and intentionally deferred.
- Verify once after the patch set is complete as a final end-to-end pass, not instead of batch-level validation.
- Treat a completed edit as the basic unit of work: keep the patch set coherent, verify it, then hand it off as one synced change.

### Final Edit Handoff

- Finish with `uv run python scripts/edit_code.py sync --paths <paths> --tests <tests> --commit-message "<message>"` (adding `--no-push` if staying local); `edit_code.py sync` owns mandatory closeout validation, commit-evidence emission, and commit/push.
- Commit once per completed edit unit; small, well-described commits are the basic unit of maintainable code.
- Commit messages should describe one coherent edit unit clearly and narrowly.
- Do not split one logical edit across multiple unsynced handoffs unless the user explicitly wants an intermediate checkpoint.
- Edit-done checklist (enforced automatically by `scripts/edit_code.py sync`):
  - targeted tests for the touched behavior via `scripts/pytest_guard.py`
  - static type diagnostics via `scripts/pyright_guard.py` / `codebase-lsp`
  - lint via `scripts/ruff_guard.py` and docstrings via `scripts/validate_python_docstrings.py`
  - commit-evidence emission (owned by `edit_code.py sync`)
  - commit the coherent edit unit and push when syncing the branch
