# User story 1 acceptance evidence

Status: **in progress**. The trusted pinned hook captured isolated CLI and
Desktop sessions automatically. The live acceptance suite remains outstanding.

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
- The stock plugin defaults to Langfuse Cloud and allows project or
  environment settings to override the destination. Global capture remains
  disabled until private routing and conflicting destinations are handled.

## Pinned build checkpoint

- Isolated Desktop session `01a23211-affa-77d0-915c-e365809aa055` ran a
  synthetic shell command and Semble MCP search. Before resume the private
  project contained exactly one `Codex Turn`, trace
  `52609b64c3733967bcea388c5e13fd5a`, with model, shell and MCP observations;
  the MCP observation included input and output. Resuming the same session
  added exactly one turn, trace `5ecb48dd8d11372dfcd53e0591a117ea`, for two
  turns in total. The Desktop turn IDs were
  `01a23211-b301-7d73-8aca-6ffcab20e05c` and
  `01a23212-54f6-7b21-b589-cb2af9f932fd`.
- Desktop chat `01a228dd-3638-7122-b9f4-640d77d3485b` produced trace
  `61ce69fe91ea6278ceaf665ca5af78d6` for turn
  `01a23206-4b0d-7793-b3df-79b0269d7475`. The local observations API
  returned model and shell observations and `semble.search`,
  `codex_app.read_thread`, and `codex_app.update_running_summary` MCP
  observations with input and output. Subsequent completed turns appeared
  under the same Desktop session. This is an existing conversation rather
  than the isolated synthetic Desktop session required by T003.
- After the user trusted the pinned hook, automatic CLI session
  `01a23201-32d0-72d0-8122-ec4d332a9ebe` produced trace
  `85bbe252af754c941e3f54e49f5d2600` with nine observations, including
  model, shell and `semble.search` input and output. After resume, the local
  project contained eleven observations across that trace and new trace
  `8635b804e863b41eb391219f7f124f94`. The pinned hook ran automatically with
  the profile configured for `http://127.0.0.1:3000`.
- Installed `private-tracing@app-foundation-local` version
  `0.4.3+appfoundation.1` from the repository's builder. The patched bundle
  SHA-256 is `786b8d706bb134c13e13da6ffe6ea7a08d1df9398ae28d40e5f70f7f2a977dab`.
  Codex discovered the pinned Stop hook both inside and outside the repository
  and reported `untrusted`. Automatic capture remains disabled in the shared
  profile.
- Fresh read-only CLI session `01a23010-37b3-73d1-a74d-9f7bc4575e64` made
  shell calls and a Semble search. Direct invocation of the installed bundle
  with an isolated profile exported to `http://127.0.0.1:3000`. Turn
  `01a23010-396a-7672-8c69-7a893ea84c38` produced trace
  `b952aa22d1e0ffd028be368ede0c9922` with nine observations, including four
  model observations, three shell observations and `semble.search`.
  The MCP observation `e3ae2fce6f847850` retained input and output and
  elapsed 181 ms, matching the rollout timestamps.
- The resumed session added turn `01a23012-70b6-7490-88e9-371bc7750f2a` and
  trace `a838c91c241e4dfe406869e11d60c4f1`. The private project went from
  one trace and nine observations to two traces and eleven observations.
  Re-exporting each rollout version preserved its trace and observation IDs
  and counts. These were real CLI rollouts passed directly to the installed
  bundle while automatic execution awaited the new trust decision.
- With the same synthetic input, a missing endpoint and a conflicting
  `LANGFUSE_BASE_URL` each produced a refusal diagnostic and exit code zero
  before any observations appeared. These were direct hook checks. T004
  still requires live-client failure handling and the unreachable-endpoint test.
- The `0.4.3+appfoundation.2` bundle returned a Codex `systemMessage` and
  exited zero when run directly with a missing private profile, a conflicting
  endpoint, or a loopback connection blocked by the sandbox. No upload
  sidecar was written for those failures. The rebuilt bundle SHA-256 is
  `48ba3ad550660ff3b9bdca075bf5f67f55e7263b573c40bfc38beddea248b57e`.
  This verifies the hook output. T004 still requires a live-client check.
- After the user trusted the new pin, three real Codex app-server turns each
  reported the expected `warning` entry in `hook/completed`, reached completed
  status in `turn/completed`, and had zero observations in local Langfuse.
  The turns exercised a conflicting endpoint, an unreadable private profile,
  and an unreachable loopback endpoint. The latter two faults used macOS
  process sandbox rules, leaving the shared profile and service available.
  `codex exec --json` omits hook completion events, so the acceptance test
  reads the app-server protocol used by Desktop.

## Live story acceptance

On December 1, 2026, the Story 1 suite passed all five checks in 9.04 seconds
with zero skips. The guarded pytest log is `.speckit/test-logs/pytest-20261201T152628Z.log`.
The suite compared the two synthetic sessions against the private observations
API at `http://127.0.0.1:3000` and ran three new app-server routing failures.

| Client | Codex turn ID | Private Langfuse trace ID |
| --- | --- | --- |
| CLI, initial | `01a23201-3796-7501-a6e1-c697073f7f8e` | `85bbe252af754c941e3f54e49f5d2600` |
| CLI, resumed | `01a23202-20b9-7670-ba5a-29bb7338ec3a` | `8635b804e863b41eb391219f7f124f94` |
| Desktop, initial | `01a23211-b301-7d73-8aca-6ffcab20e05c` | `52609b64c3733967bcea388c5e13fd5a` |
| Desktop, resumed | `01a23212-54f6-7b21-b589-cb2af9f932fd` | `5ecb48dd8d11372dfcd53e0591a117ea` |

| Field | Observed coverage |
| --- | --- |
| Session and turn identity | Each client retains exactly its initial and resumed traces under one session. The exporter receipts contain both exact Codex turn IDs and the stored observation IDs are unique. |
| Prompt and response | Both CLI prompts match the rollout exactly at turn and model level. Both isolated Desktop rollouts lack a separate prompt event and their turn inputs are empty. The final response matches the rollout exactly on all four turns and appears in the model output. |
| Model and token usage | The model name and five token buckets match all ten model calls, including cached input and reasoning output. |
| Shell and MCP | The shell wrapper retains the exact input, returned payload and timestamps. MCP names, arguments, results and millisecond timestamps match the native records. The shell exit outcome is visible in the returned payload. |
| Timing and reasoning | Every observation has ordered start and end timestamps. The Desktop resume retained the emitted reasoning summary. The other three turns emitted no summary. |
| Attachments and subagents | These synthetic turns emitted neither field. Their end-to-end export coverage remains unverified. |
| Failure routing | Missing profile, conflicting destination and unreachable loopback each produced a warning while the turn completed and left the private session query empty. |
