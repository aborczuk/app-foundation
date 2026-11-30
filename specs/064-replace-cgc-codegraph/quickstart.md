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

## Editing and commits

Session bootstrap prepares the UV cache and reports `bootstrap_ok`. A cache
setup failure reports `detail` and exits nonzero. CodeGraph starts through its
own MCP registration when a client connects.

The edit hook records changed paths. `edit_code.py sync` runs validation,
records evidence, and clears tracked paths after committing. Git pre-commit
still validates staged content when matching validation evidence is absent.
