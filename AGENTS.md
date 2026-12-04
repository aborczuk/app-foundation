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

### Bounded reads

1. **Semble** (`semble`) owns semantic search and related-code discovery. Start there for codebase research. The MCP launcher uses `.venv/bin/semble --content all` and preserves the cache at `.codegraphcontext/semble-cache`.
2. **CodeGraph** (`codegraph`) owns structural discovery and its SQLite index. The pinned binary serves MCP from the checkout and exposes `explore`, `search`, `callers`, `callees`, `impact`, and `status` with the `codegraph_` prefix.
3. **codebase-lsp** runs `uv run python -m mcp_codebase` from the checkout. Pyright powers `get_type` and `get_diagnostics`.
4. **Bounded reads** use `scripts/read_code.py window` for targeted ranges in larger source files and `scripts/read_markdown.py` for Markdown headings. Files up to 350 lines may be read whole.
Read files up to 350 lines directly. For larger files, use `scripts/read_code.py window` with a targeted range of at most 350 lines; use `scripts/read_markdown.py` to navigate Markdown headings.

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

### Repository Reading

Resolve helper scripts and their uv project from the Foundation root, which defaults to this repository's root. If the run supplies a separate Foundation root, keep the task checkout as the tool working directory and invoke helpers with `uv run --project <foundation-root> --no-sync python <foundation-root>/scripts/<helper>.py`. Pass absolute paths for files in the task checkout.

1. If you know the file or symbol, read it directly. A full-file read of up to 350 lines is allowed; for a larger file, use an explicit offset/limit or line range of 350 lines or fewer.
2. If you do not know where the code is, make one focused repository search, follow a useful result, and read that file directly. Reuse the located path and avoid repeating searches for the same code.
3. Each `read_code.py window` may contain up to 350 lines inclusive (`end - start + 1 <= 350`). For Markdown, use `scripts/read_markdown.py --headings <file>` or `scripts/read_markdown.py <file> "<exact heading>"`. Direct full-file reads over 350 lines are denied. Use focused `rg -n <pattern> <path>` searches to locate unknown files or symbols, then read the relevant file directly.
   - Do not probe the hooks with broad shell searches, oversized source windows, or raw `git diff`; these are rejected and counted as tool failures. Read directly when you know what to inspect, and use the Foundation `scripts/git_diff_guard.py` for diffs.
4. If a helper is unavailable, read the current task-checkout file directly with a bounded window.

### Benchmark task containers

- In Harbor benchmark containers, this Foundation `AGENTS.md` is appended to the task instructions. It may not exist inside the task checkout (usually `/app`); follow the injected instructions instead of trying to read `/app/AGENTS.md`.
- Keep the task checkout as the tool working directory, but invoke Foundation helpers through `BENCHMARK_FOUNDATION_ROOT`, for example `uv run --project "$BENCHMARK_FOUNDATION_ROOT" --no-sync python "$BENCHMARK_FOUNDATION_ROOT/scripts/read_code.py" window /app/path/to/file.py 1 80`. Never run Foundation scripts via relative paths or bare `uv run` from the task checkout: that can create an empty task-local `.venv` and make later test commands select Python without pytest.
- Use the task prompt and repository configuration to identify files and tests. When a path is known, read it directly. When it is unknown, make one focused search and reuse the result.
- Run focused acceptance tests and checks configured by the task repository. Do not apply Foundation-only Pyright, Ruff, or docstring policies to unrelated external repositories unless that repository explicitly configures them.
- To inspect a failed pytest run, pass its printed log path as `pytest_guard.py show --log <log-path>`; do not pass the path as a positional argument.

- Edit-done checklist:
  - targeted tests for the touched behavior using the task repository's configured test runner; use `scripts/pytest_guard.py` only when the target uses pytest
  - static type diagnostics via `scripts/pyright_guard.py` / `codebase-lsp` when configured for the target repository
  - lint via `scripts/ruff_guard.py` and docstrings via `scripts/validate_python_docstrings.py` when configured for the target repository
  - commit the coherent edit unit and push when syncing the branch
