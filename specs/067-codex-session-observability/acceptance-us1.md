# User story 1 acceptance evidence

Status: **in progress; not accepted**. CLI turn capture works after hook trust
was granted. The installed plugin still omits nested MCP calls, and the
Desktop checkpoint is outstanding.

## Capture checkpoint

- Tested Codex CLI `0.171.0-alpha.13.2`, Node `v25.8.1`, and the official
  Langfuse tracing plugin `0.4.3` with the private endpoint
  `http://localhost:3000` supplied to the test process.
- Synthetic CLI session `01a22ff2-1612-7aa2-baf4-4b46b95d05af` ran a shell
  command and an MCP tool call and was resumed once. No corresponding trace
  was found in the private project, so turn counts, model observations and
  deduplication could not be verified. The installed Codex client's
  `hooks/list` reported the plugin's `Stop` hook as enabled and `untrusted`,
  with no hook-loading errors. Codex skips the hook pending trust review.
- An isolated direct invocation of plugin `0.4.3` read a fabricated rollout
  and uploaded it to `http://127.0.0.1:3000`. The local observations API
  returned `Codex Turn` and `LLM` for trace
  `7c54aec70099c3e8699dbe6a14a17deb`. The test used temporary process-local
  credentials and did not change hook trust or global tracing configuration.
- A real Desktop session has not been tested. The available computer-use tool
  denies access to the Codex app; a supported way to perform the Desktop check
  is still needed.
- After the user trusted the hook, synthetic CLI session
  `01a22ffb-9fdb-7dd3-a94a-e547b5467268` ran and resumed once with the private
  endpoint and credentials supplied to its process. The local Langfuse API
  returned two distinct traces, `48133ce5cbbcea02da398ccbcf5338cb` and
  `6aef14357fdf8660c9bf33f0ddfc8ac5`, each with `Codex Turn` and `LLM`
  observations. The first also had three `exec` observations. The session
  rollout confirms three shell calls and no MCP call, so it does not establish
  MCP capture or full deduplication behavior.
- A subsequent synthetic CLI session `01a23001-5e9f-7ec3-9a3d-285b49fa93a0`
  successfully called the Semble `search` MCP tool. Its local trace
  `7328b7d13210a09990955133f7c1d81d` contained `Codex Turn`, `LLM` and
  `exec` observations, but no MCP observation. MCP capture therefore fails
  this checkpoint with the tested plugin and client versions.
- The synthetic rollout contains `event_msg.item_completed` with item type
  `McpToolCall`. Plugin `0.4.3` uses older `mcp_tool_call_begin/end` events to
  identify MCP calls and misses that item. [Langfuse's upstream fix](https://github.com/langfuse/codex-observability-plugin/pull/106)
  was open at verification time. Its proposed implementation records the
  completion timestamp for both ends of newly created MCP observations.
- A second CLI session `01a23005-57b6-7083-9dea-59bf82e95fae` ran with both
  exporters scoped to loopback. The native receiver saw 1,637 spans and the
  named MCP span carried conversation, turn, call and timing fields. Only
  that span was forwarded to the private project, which stored
  `mcp__semblesearch` as observation `138a8ef631848d8e` on trace
  `038d11e81ea780c3a44e155726ed3e8c`. The same turn's plugin trace was
  `dff33e7d6eb5e887a45fa4fec09ac7d8` and still omitted MCP. The native span
  did not contain MCP input or output. Native OTel alone does not satisfy the
  combined turn and MCP evidence requirement.
- An isolated parser prototype replayed that synthetic rollout under test
  session `71827f4c-747d-482f-9734-7833985b4d37`. The private API returned one
  `semble.search` observation, `bde1d356ffc799aa`, on the `Codex Turn` trace
  `4057af689a236c5d672870bdca461cac`. Input and output were present and the
  start and end timestamps spanned 307 ms. Both exports yielded the same
  trace, MCP observation ID and seven total observations. The prototype used
  the completion event's explicit start and end timestamps and ran outside
  the installed plugin. Acceptance still requires a supported capture path
  with live evidence from new and resumed Desktop and CLI turns.
- The installed plugin defaults to Langfuse Cloud and allows project or
  environment settings to override the destination. Global capture remains
  disabled until private routing and conflicting destinations are handled.

The deployment's separate synthetic ingestion and restore test does not prove
Codex session capture. Complete T003 and the live checks in T004 before marking
this story accepted.
