# Discovery runtime and process ownership

## Purpose

The checkout uses Semble for semantic search, CodeGraph for structural analysis,
codebase-lsp for Python types and diagnostics, and bounded disk reads for
current source. Agents connect to the first three over MCP stdio.

## Active design and runtime symbols

| Layer | Entrypoint and owner | Readiness and reuse |
|---|---|---|
| Semble | The agent's MCP client starts `.venv/bin/semble --content all`. The server exposes `search` and `find_related`. | `scripts/semble_mcp_readiness.py:check_semble_mcp_readiness` checks initialization, the tool list, and live search. The MCP process reuses its loaded model and on-disk cache at `.codegraphcontext/semble-cache`. |
| CodeGraph | The agent's MCP client starts `node_modules/.bin/codegraph serve --mcp`. Upstream `MCPServer.start` launches a stdio proxy and connects to the checkout's daemon. The daemon shares `MCPEngine` across `MCPSession` connections for that checkout. | `codegraph_status` reports native index state. Upstream `awaitCatchUpGate` gates the first structural query after a disconnected edit. The daemon keeps the SQLite index and watcher open while clients are active and during its upstream idle grace period. |
| Structural CLI | `scripts/read_code_native.py:_query` opens one MCP `ClientSession` per command. `scripts/read_code_health.py:native_codegraph_status` routes the CLI status command to the same backend. | The CLI checks the MCP server identity against the pin and forwards upstream pending-file notices. Its stdio client can reuse the checkout daemon. |
| codebase-lsp | `uv run python -m mcp_codebase` invokes `server.main` and `create_server`. `get_diagnostics_impl` runs Pyright for each diagnostics call. `get_type_impl` requires a ready `PyrightClient` from `CodebaseLSPServer.start_pyright`. | List `get_type` and `get_diagnostics`, then run diagnostics on a Python file. The current stdio entrypoint starts FastMCP only, so `get_type` reports `LSP_UNAVAILABLE` unless the server owner has started the Pyright client. |
| Bounded source | `scripts/read_code.py:read_code_window` and `scripts/read_markdown.py` read files directly. | Each call reads current disk content. This path also works while CodeGraph is pending or unavailable. |

[Upstream CodeGraph MCP entrypoint](https://github.com/colbymchenry/codegraph/blob/v1.6.6/src/mcp/index.ts)
[Daemon ownership](https://github.com/colbymchenry/codegraph/blob/v1.6.6/src/mcp/daemon.ts)
[Catch-up gate](https://github.com/colbymchenry/codegraph/blob/v1.6.6/src/mcp/tools.ts#L2306)

## Model and runtime policy

- Semble owns its CPU embedding runtime and the `minishlab/potion-code-16M-v2`
  model. The published model weights use F16. The installed Semble and Model2Vec
  runtime control compute precision.
  [Semble](https://github.com/MinishLab/semble)
  [Model card](https://huggingface.co/minishlab/potion-code-16M-v2)
- CodeGraph `1.6.6` uses native CPU parsing with Tree-sitter and SQLite graph
  storage. Pyright uses static analysis. For these tools, inference models,
  accelerator selection, and precision settings are inapplicable.
- The native CodeGraph index lives in the checkout's ignored `.codegraph/`
  directory. The repository keeps validation evidence and Semble cache under
  `.codegraphcontext/`.

## Startup and expected cold starts

1. Install dependencies and initialize the checkout once using the
   [CodeGraph quickstart](../../specs/064-replace-cgc-codegraph/quickstart.md).
   Initial graph creation scans the checkout. Afterward, a cold MCP connection
   opens the existing SQLite index, and the first structural query can wait
   for catch-up. The daemon handles ongoing edits after startup.
2. Open a new agent session to load the checkout MCP configuration. Run
   `codegraph_status` and one structural query. Pending files indicate the
   watcher has work queued. Use a bounded source read when exact current
   content is needed.
3. Run a short Semble search. The first search initializes the embedding model
   and may populate the semantic cache. Later searches can reuse both the
   loaded process and the cache.
4. Run a Python diagnostics call. The Pyright diagnostics subprocess starts
   per request. An initialized `PyrightClient` can serve multiple type requests.
