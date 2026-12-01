# Codex Agent Instructions for app-foundation

# Here are the critical principles:
## Human-First Decisions (NON-NEGOTIABLE)
- the human owner is the ultimate decision-maker
- ask targeted clarification when requirements are ambiguous
- do not assume engineer / architect / product-owner roles
- for destructive, security-sensitive, or hard-to-revert changes, propose a plan and wait for explicit approval

## IV. Test Driven Verification First (NON-NEGOTIABLE)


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

Resolve helper scripts and their uv project from the Foundation root, which defaults to this repository's root. If the run supplies a separate Foundation root, keep the task checkout as the tool working directory and invoke helpers with `uv run --project <foundation-root> --no-sync python <foundation-root>/scripts/<helper>.py`. Pass absolute paths for files in the task checkout.

1. Use Semble `search(query, repo=<task-repo-root>, top_k=5, max_snippet_lines=10)` for a first anchor. Use `find_related(file_path, line, repo=<task-repo-root>, top_k=5, max_snippet_lines=10)` for related code.
2. Use CodeGraph for structural questions about the anchored symbol. The guarded CLI supports `read_code.py find name|pattern|variable <query>` and `read_code.py analyze callers|calls|impact <symbol>`. Run `uv run --no-sync python scripts/read_code.py analyze status` for the upstream index state.
3. Read the exact source with `uv run --no-sync python scripts/read_code.py window <file> <start> <end>`. Keep each window at 40 lines or fewer. For Markdown, use `scripts/read_markdown.py --headings <file>` or `scripts/read_markdown.py <file> "<exact heading>"`. Direct shell reads and broad text searches are denied by the repository hooks.
4. If Semble MCP is unavailable, use `uv run --no-sync python scripts/read_code.py context "<query>" --path <file>` or the Semble CLI with `SEMBLE_CACHE_LOCATION=.codegraphcontext/semble-cache`. Use `--next-candidate` or `--candidate-index N` to move through results. Request `--inline-body` after the bounded context call for the same query.
5. If CodeGraph reports pending files or is unavailable, use a bounded disk window for current content. CodeGraph reconciles edits itself, including edits made while disconnected. Installation and one-time initialization are documented in the [CodeGraph quickstart](specs/064-replace-cgc-codegraph/quickstart.md).

- Edit-done checklist (enforced automatically by `scripts/edit_code.py sync`):
  - targeted tests for the touched behavior via `scripts/pytest_guard.py`
  - static type diagnostics via `scripts/pyright_guard.py` / `codebase-lsp`
  - lint via `scripts/ruff_guard.py` and docstrings via `scripts/validate_python_docstrings.py`
  - commit-evidence emission (owned by `edit_code.py sync`)
  - commit the coherent edit unit and push when syncing the branch
