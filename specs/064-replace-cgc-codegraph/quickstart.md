# CodeGraph cutover quickstart

For structural lookup use `read_code.py find name|pattern|variable` or
`read_code.py analyze callers|calls|impact|status`. The adapter opens the pinned
CodeGraph 1.6.6 MCP proxy for one bounded request. The upstream daemon owns
index reuse and synchronization. The proxy reports upstream pending files,
version details, and tool errors. Use Semble for semantic search and
`read_code.py window` for current source when CodeGraph reports pending files
or is unavailable.

`uv run --no-sync python scripts/pytest_guard.py run -- specs/064-replace-cgc-codegraph/.speckit/acceptance-tests/story-1.py`
exercises native freshness and the CLI's diagnostic contract. Install the
locked native executable with `npm ci` before running acceptance.

Session bootstrap prepares the UV cache and reports `bootstrap_ok`. A cache
setup failure reports `detail` and exits nonzero. CodeGraph starts through its
own MCP registration when a client connects.

The edit hook records changed paths. `edit_code.py sync` runs validation,
records evidence, and clears tracked paths after committing. Git pre-commit
still validates staged content when matching validation evidence is absent.
