# CodeGraph cutover quickstart

## Start the discovery tools

1. From the checkout root, install the locked Python and Node dependencies.

   ```sh
   uv sync --locked
   npm ci
   ```

2. Initialize the native index once in this checkout.

   ```sh
   ./node_modules/.bin/codegraph init --yes --local-only .
   ```

   CodeGraph stores its index in the ignored `.codegraph/` directory. The
   checked-in Codex and Claude registrations launch the local binary. Open a
   new session after changing registrations so the client loads them.
3. Run `codegraph_status` and look for the running version, indexed file count,
   and any pending files. From the shell, run
   `uv run --no-sync python scripts/read_code.py analyze status`.

Harbor uses the same locked CodeGraph version in the preinstalled benchmark
image. Its MCP profile locates the binary and index inside the benchmark checkout.

## Use and verify CodeGraph

For structural lookup use `read_code.py find name|pattern|variable` or
`read_code.py analyze callers|calls|impact|status`. The adapter opens the pinned
CodeGraph 1.6.6 MCP proxy for one bounded request. The upstream daemon owns
index reuse and synchronization. The proxy reports upstream pending files,
version details, and tool errors. Use Semble for semantic search and
`read_code.py window` for current source when CodeGraph reports pending files
or is unavailable.

The first connection to an initialized checkout starts or joins the upstream
daemon. It opens the SQLite index and catches up on edits made while no client
was connected. In an open session, a structural answer can report pending
files while synchronization is in progress. Read the current file directly
when that happens. Use the upstream initialization command if status reports
that the checkout has no index. See the
[discovery runtime guide](../../docs/governance/read-code-stdio-worker.md) for
process ownership and startup behavior.

Treat the checked-in registration, the live tool list, and a successful call
as three separate checks. The repository's acceptance tests launch the real
backends. A contract test of an error response only verifies the caller's
handling of that response.

## Acceptance commands

`uv run --no-sync python scripts/pytest_guard.py run -- specs/064-replace-cgc-codegraph/.speckit/acceptance-tests/story-1.py`
exercises native freshness and the CLI's diagnostic contract. Install the
locked native executable with `npm ci` before running acceptance.

`uv run --no-sync python scripts/pytest_guard.py run -- specs/064-replace-cgc-codegraph/.speckit/acceptance-tests/story-2.py`
exercises live bootstrap, edit validation, and commit in isolated checkouts
and checks the Python lock, MCP registrations, and cache ownership.

`uv run --no-sync python scripts/pytest_guard.py run -- specs/064-replace-cgc-codegraph/.speckit/acceptance-tests/story-3.py`
runs CodeGraph, Semble, and codebase-lsp over MCP and reads the same source
with the bounded local reader.

## Cutover acceptance results

| Story | Result | Evidence |
| --- | --- | --- |
| 1. Keep structural answers current | Pass | Five checks covered the real CodeGraph binary, pending edits, first lookup after disconnect, and guarded CLI behavior. The CLI error-response fixture checks the adapter contract. |
| 2. Remove repository-owned refresh | Pass | Six checks covered bootstrap, edit validation, and Git commit in isolated checkouts. Config and lockfile assertions checked removal of refresh ownership and the CGC/Kuzu dependencies. |
| 3. Preserve the other discovery layers | Pass | One checkout returned a real CodeGraph callee, a Semble search hit, a Pyright assignment diagnostic, and current source from a bounded read with the CodeGraph daemon stopped. The first reconnect saw the changed callee. |

The three MCP servers launched with the checked-in arguments. CodeGraph
exposed `explore`, `search`, `callers`, `callees`, `impact`, and `status`.
Semble exposed `search` and `find_related`. codebase-lsp exposed
`get_diagnostics` and `get_type`. Story 3 invoked CodeGraph status, callers
and callees, Semble search, and codebase-lsp diagnostics. The host checkout
also indexed 372 files and returned a symbol lookup through the guarded CLI.

## Editing and commits

Session bootstrap prepares the UV cache and reports `bootstrap_ok`. A cache
setup failure reports `detail` and exits nonzero. CodeGraph starts through its
own MCP registration when a client connects.

The edit hook records changed paths. `edit_code.py sync` runs validation,
records evidence, and clears tracked paths after committing. Git pre-commit
still validates staged content when matching validation evidence is absent.

## Deterministic Operator Runbook Notes

### Recovery Delta Validation Notes




<!-- speckit_implement_docs:entry_id=064-cutover:runbook -->
- All three acceptance stories passed. CodeGraph 1.6.6 indexed the host checkout with zero pending changes. For an unavailable graph or pending edits, use the bounded local reader for current source.

## Decision Log


<!-- speckit_implement_docs:entry_id=064-cutover:decision_log -->
- Pin native CodeGraph 1.6.6 so the upstream checkout daemon owns index freshness. Replace CGC and Kuzu and retire repository refresh hooks while preserving edit validation, commit evidence, Semble, and Pyright diagnostics. Runtime cutover and retirement are recorded in commits 0a1538e and 35f649c.
