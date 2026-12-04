# Benchmark execution and analytics

## Purpose

Run a Harbor task with the same verifier and starting image under multiple Codex profiles. Use the saved task bundles to compare outcome, timing, tokens and cost. Send the measured trace and verifier scores to Langfuse when you need to inspect runs together.

## Active runtime

| Owner | Runtime entrypoint and responsibility |
| --- | --- |
| Benchmark operator | The installed `benchmark-run` command calls `benchmark_execution.cli.main` to load the catalog, run the tasks, save one bundle per task, and optionally export those bundles. |
| Trial coordinator | `benchmark_execution.runner.run_batch` limits concurrency to the profile setting. `_resolve_harbor` checks the CLI version and `_launch_attempt` owns a local Harbor subprocess, its output directory, the outer deadline and W3C trace propagation. `harbor_adapter.build_harbor_config` binds task paths, agent options and the Docker environment. |
| Docker and Harbor | Harbor 0.27.0 uses Docker for isolation. `BaseInstalledAgent.setup` honors `skip_install` and still calls `Codex.configure` for each trial. `Codex.run` executes the CLI, and Harbor captures the agent artifacts and runs the verifier. |
| Codex and MCP | Each container has its own Codex session. Profile MCP servers use stdio, with `semble --content all`, `codegraph serve --mcp` and `python -m mcp_codebase` in the example foundation profile. The image supplies the server executables and dependencies. |
| Collection and export | `benchmark_execution.results.collect_result` reads Harbor and Codex artifacts. `benchmark_execution.runner.export_persisted_attempt` runs a separate bounded Python process whose `benchmark_execution.langfuse_export.export_result` submits the OpenTelemetry trace and associated scores over HTTP. |

The example catalog selects `openai/gpt-6.2-sol` with medium reasoning and pins the container CLI to Codex 0.171.0. Change the model and reasoning in the catalog. The hosted model provider controls inference device and numerical precision. Local MCP processes use their own backend settings in the image. The Docker host must support the selected image architecture.

## Runtime setup and warmup

1. Install the benchmark extra and the separate Harbor CLI.

   ```sh
   uv sync --locked --extra benchmark
   uv tool install harbor==0.27.0
   harbor --version
   docker info
   ```

2. Select a trusted local task directory with `task.toml`, an instruction, a known starting repository or image and an independent verifier. Use a binary `reward` of `1` for pass or `0` for fail. Prepare one image with the pinned toolchain below for all compared profiles.
3. Supply model access through the Harbor runtime environment. For OpenAI API access, use `OPENAI_API_KEY`. For an explicitly authorized Codex login in a trusted local Docker trial, set `CODEX_AUTH_JSON_PATH` to the host login file. Keep keys and auth file contents out of the task, catalog, image and commands you share. Allow the container to reach the model.
4. Run one isolated trial with the CLI below to verify startup. Check the verifier artifact, resolved model and container CLI version. Confirm the trial log has no agent installation commands. Use a new run ID for the measured run.

Docker layers may be cached on the host. Every task starts a new Harbor job, container and Codex session with its own trace. The MCP processes belong to that session. Index and provider prompt cache reuse varies by backend. Cold starts can include a pull, container creation, agent configuration, MCP activation and the first model request. Use `environment_setup`, `agent_setup` and `agent_execution` to identify the slow interval. For profile comparisons, inspect `agent_execution` alongside the end-to-end wall time.

### Pinned Codex toolchain

Extend a GNU/Linux task image with [benchmark-codex.Dockerfile](../config/benchmark-codex.Dockerfile). The toolchain stage pins Codex 0.171.0, CodeGraph 1.6.6, Node 22.22.0 with its bundled npm, and Debian's ripgrep package. The task base supplies its system libraries and task dependencies. The build checks that the copied tools work in the final image.

```sh
docker build --file config/benchmark-codex.Dockerfile \
  --build-arg TASK_BASE_IMAGE="$TASK_BASE_IMAGE" \
  --tag benchmark-task:codex-0.171.0 config
```

Set `environment.docker_image` in the task's `task.toml` to the resulting image. Use the same image ID or registry digest for the control and variant. Set `preinstalled_agent: true` once in the profile catalog, as in the example. This sets Harbor's `skip_install` for every profile. Harbor still prepares per-trial credentials and configuration and records the installed CLI version. Catalogs without this setting use Harbor's normal install flow.

### Foundation runtime in the task image

Set `runtime_root` in the catalog to the Linux path of the prepared Foundation runtime. The example uses `/opt/app-foundation`, separate from the task checkout at `/app`. Semble and the LSP use `{runtime_root}` to find their executables. CodeGraph uses the preinstalled binary and starts `codegraph serve --mcp` against the task's working directory with telemetry disabled. Initialize that checkout with `codegraph init --yes --local-only .` in the prepared task environment when the task needs graph evidence. The server's watcher and checkout-local index handle subsequent edits. Keep profile source paths, such as `codex_hooks_path`, relative to the host catalog.

Build the task image with `uv` on its PATH. Add the pinned Foundation runtime at `runtime_root` and install its locked dependencies during the image build. The included [benchmark-foundation.Dockerfile](../config/benchmark-foundation.Dockerfile) layers the runtime onto an existing task image. For a steady-state comparison, start from a task image with the Semble index already warmed, then use the same final image for baseline and Foundation; otherwise Foundation preflight correctly fails before the trial starts. Set the build platform to match the task image, such as `linux/amd64`. For tasks that exercise Speckit or repository edit governance, use the Foundation checkout as the task's working directory and retain its Git metadata and starting branch. For tasks with a separate application working directory, keep the Foundation runtime at an absolute path. Checkout-scoped guards track the repo containing the scripts.

```sh
docker build --platform linux/amd64 --file config/benchmark-foundation.Dockerfile \
  --build-arg TASK_IMAGE="$TASK_IMAGE" \
  --tag benchmark-task:foundation .
```

The example's `codex-runtime` component supplies the Codex compaction threshold and prompt, the per-tool-result output limit, and the project's PreToolUse hooks. Hook commands run with the image runtime's Python environment. Select that component only for trusted task images and hook sources. Harbor uses Codex's noninteractive hook-trust bypass in those trials. The baseline omits that component and uses Codex defaults. [Codex hook configuration](https://learn.chatgpt.com/docs/hooks)

### Prebuilt discovery indexes

For a steady-state comparison, layer [benchmark-semble.Dockerfile](../config/benchmark-semble.Dockerfile) on the pinned task image. It warms and verifies the Semble cache, then initializes CodeGraph in the same task checkout. Build it for the same container user and checkout Harbor will use, then pin that image for both profiles. Supply `FOUNDATION_ROOT` and `SEMBLE_REPO` as build arguments when those paths differ from `/opt/app-foundation` and `/app`.

```sh
docker build --platform linux/amd64 --file config/benchmark-semble.Dockerfile \
  --build-arg TASK_IMAGE="$TASK_IMAGE" \
  --tag benchmark-task:warm config
```

### Validate a separate checkout

Use the target's existing environment and validation command. Run the pytest guard from the separate Foundation installation. It uses the target's preinstalled `.venv` or the task image's Python on `PATH`. Add `--python /path/to/target/python` after `run` to select a different target interpreter. Use the same target root with `show` to find the logs.

```sh
uv run --project "$FOUNDATION_ROOT" --no-sync python "$FOUNDATION_ROOT/scripts/pytest_guard.py" \
  --target-root "$TARGET_ROOT" run -- tests/unit
uv run --project "$FOUNDATION_ROOT" --no-sync python "$FOUNDATION_ROOT/scripts/edit_code.py" \
  --target-root "$TARGET_ROOT" validate --paths src/example.py --test-command 'python -m pytest tests/unit'
```

The edit guard passes `--test-command` as arguments without a shell. For inline environment assignments, prefix the command with `env`. The `sync` subcommand takes the same selection and a commit message, then commits those paths and uses the target's configured Git upstream. Add `--no-push` for a local commit. Harbor trials can leave the patch in the working tree for the verifier.

## Run and compare profiles

Set `TASK_DIR` to the absolute path of the Harbor task. For a separate project, compare `baseline` with `foundation-readers` to measure the effect of adding Semble. Both use the original Harbor task prompt. Use `foundation` for the full Foundation workflow in its own checkout, including `AGENTS.md` and the Semble, CodeGraph, and codebase LSP MCP servers. Select `hooks-and-limits` to isolate the Codex hooks and token settings. After installation, `benchmark-run` can be called from any directory with paths to your own catalog, tasks, and output directory.

Pass `--env-file /path/to/app-foundation/config/langfuse/.env.local` to load the local Langfuse project credentials and ID. The runner derives the project page URL from that project ID and the private loopback endpoint; pass `--project-url` only when you need a non-default endpoint. The pinned Codex trace bundle is built during preflight from the installed Codex plugin cache, so missing setup fails before Harbor starts.

```sh
uv run --no-sync benchmark-pair-run \
  --config config/benchmark_profiles.example.yaml \
  --task "$TASK_DIR" --output-dir ./benchmark-runs \
  --run-id invoice-001 --env-file config/langfuse/.env.local
```

The optional `--env-file` reads local Langfuse credentials directly from a Compose env file. Only the Langfuse project keys are loaded; unrelated service secrets are ignored. Compose project keys are mapped to the exporter's canonical names, and the endpoint is inferred from `--project-url` unless configured in the process environment or file. Existing process environment values take precedence. The command never writes credentials to its manifest or comparison report.

The paired command runs the baseline and foundation profiles sequentially with the same task directories, run ID, model, reasoning effort, timeout, and complete task-tree fingerprint. It records hashes for the runner package, `pyproject.toml`, and `uv.lock`. It resolves each configured Docker image to its local immutable image ID, records that ID, and checks that the task tree, profile catalog, code, and image identity stay unchanged between profiles. It always requests Langfuse export, writes `paired-run.json` as it progresses, and saves one side-by-side HTML report per task. A verifier failure or rejected Langfuse export makes the command exit nonzero while preserving the manifest, result bundles and reports for diagnosis. Interrupted runs retain progress; an existing run ID is rejected so prior evidence cannot be overwritten. Use a fresh run ID to repeat a comparison.

Repeat `--task` for a batch. Keep the task, image, verifier, model, reasoning and timeouts fixed. Use `foundation-minus-semble` to remove one component or `foundation-plus-specify` to add an experimental skill. Further variants are YAML catalog changes. The manifest records the hashes and resolved inputs so comparisons can be audited; model responses can still vary between separate runs.

For profiles with Foundation shell hooks, Semble, or CodeGraph, Harbor runs the applicable checks inside the task container during agent setup. It checks the bounded Git diff redirect, pytest collection for Python targets, a fresh Semble MCP search against the prebuilt cache, and CodeGraph status plus a structural MCP query against the prebuilt task index. A failure stops the trial before Codex makes a model request. The outcomes are in `harbor/trial/<trial>/agent/foundation-preflight.jsonl`.

Each task writes `tool-failures.json` with counts and links to the first diagnostic for each error. The local HTML comparison shows these groups alongside model and tool timings, including for earlier runs with retained logs.

Each attempt writes `<output-dir>/<run-id>/<profile>/<task>/result.json`. Compare `verifier_result`, `wall_clock_seconds`, `usage_totals` and `component_breakdown` across the attempts. `harbor-config.json` records the resolved job and its trace context. `harbor.log` and `harbor/trial/` contain the launcher, trial and independent verifier evidence. Harbor copies the captured Codex stream, trajectory and available Codex session JSONL under the trial's `agent/` directory. It also copies `benchmark-workflow.jsonl` there when instrumented foundation commands ran. Other agent paths outside the Harbor run are outside this collection boundary.

## Langfuse lookup and failure recovery

To publish, configure `LANGFUSE_BASE_URL` or `LANGFUSE_HOST`, plus `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY`, through the host environment or `--env-file`. Use an HTTPS destination or a loopback HTTP instance. For the private project, also set `LANGFUSE_PRIVATE_BASE_URL` to the same loopback HTTP URL and provide `LANGFUSE_INIT_PROJECT_ID` (or an explicit `LANGFUSE_PROJECT_URL`). The paired benchmark command always exports both profiles and validates the project URL, endpoint, credentials and pinned Codex bundle before it starts Harbor. If the generated bundle is missing, preflight builds it from the installed `codex-observability-plugin` 0.4.3 cache and verifies its pinned hash. Missing or mismatched settings stop the run immediately. The single-profile command exports only when passed `--export-langfuse`. Export credentials stay on the host and are removed from the Harbor environment. Benchmark observations use the `harbor-benchmark` environment for filtering.

In Langfuse, look up `result.json`'s `trace_id` or open the session named by the shared run ID. Check the task and profile on each `benchmark.task` root, its measured child intervals and the `verifier.status` and `verifier.reward` scores. For the private local project, the pinned Langfuse Codex plugin replays each retained rollout under the task trace and owns the native per-turn generation and tool observations, including their available input and output. The benchmark exporter adds the task root, measured components, aggregate usage and verifier scores; it does not recreate per-call Codex observations. `codex-timings.json` is the local projection of model timing, tool timing, and per-call tool inputs and outputs used by the comparison report. The read APIs can query Observations v2 by `sessionId` or `traceId` and Scores v3 by `traceId`. [Langfuse public API](https://langfuse.com/docs/api-and-data-platform/features/public-api)

Allow for ingestion delay after `accepted`. Export runs after local persistence. Each task's export status appears in the CLI summary and the exporter has an eight-second deadline per task. On `configuration_missing`, check the environment. On an HTTP 401 or 403, check the endpoint and project keys. On timeout or request failure, check service health and network access. Use the existing bundle immediately to inspect the verifier result. Replay of a saved bundle requires separate tooling. A new CLI run needs a fresh run ID.

The benchmark returns exit code 1 for a non-passing task even if its trace arrived. Exit code 2 indicates invalid inputs or a command error before the summary. For an agent or verifier timeout, inspect the respective Harbor phase and configured deadline. A missing verifier reward can produce a timeout, error or unknown outcome depending on the available lifecycle evidence.

## Coverage and live verification

- Harbor owns the measured lifecycle intervals and verifier reward. Harbor usage fields take precedence, with the matching Codex turn supplying missing counts when available. Input can already include cached input. Compare cached and uncached counts without adding the cached value again. Cost is the source's estimate. Null means unmeasured and zero means a measured zero.
- Supported foundation boundaries capture real elapsed time for executed validation, edit tracking and QA attempts. The local timing projection reads model usage, model-visible tool call/output pairs, and executed command/tool boundaries from retained Codex JSONL; model durations are estimates between recorded events and can include orchestration and tool time. Tool durations show both model-visible outer calls and nested shell or MCP operations; nested rows link to their containing outer call, so their durations overlap and must not be added together. The comparison report includes each recorded tool input and output in expandable fields. A configured tool might never be invoked. Provider inference and internal thinking durations remain unavailable. Concurrent component intervals can overlap, so their sum may exceed the task wall time.
- A controlled live `price-total` Docker check used one image and verifier with baseline, foundation and foundation without Semble. Each earned reward 1. Agent setup took 43–47 seconds and execution took 21–32 seconds. Baseline recorded 84,529 input tokens, foundation 197,034, and the ablation 143,338, with most input cached. Each profile ran once. Those results are a startup and usage example, with repeated runs needed to estimate profile effects.
- The `invoice-telemetry` live trial recorded the verifier, validation intervals and two QA attempts on one trace. Agent setup took 81 seconds and agent execution 86 seconds. Semble, CodeGraph and read-code appeared in the observed tool events. Native LSP remains unverified in that trial.
- A live Harbor comparison through Langfuse 4.88.0 published two `price-total` trials in one session. Both earned reward 1, with distinct trace IDs and matching local and remote usage totals and timings. Agent setup took 119 and 131 seconds during the overlapping runs. Agent execution took 27 and 34 seconds. A separate attempt to export with invalid Langfuse credentials returned `trace_http_401` and left the saved bundle byte-for-byte intact.

Run the guarded checks after configuring the same Docker, model and Langfuse settings. `HARBOR_LIVE_TASKS` selects tasks for the profile comparison. Add `RUN_HARBOR_DOCKER=1` to exercise the separate Docker pass, fail and timeout check. Set `HARBOR_LIVE_RUNTIME_IMAGE` to a Docker image with uv, Python 3.12 or newer, and curl to check that Codex runs a hook from a configured runtime path with both limits loaded. `HARBOR_TELEMETRY_TASK` selects a task that exercises the real edit, validation and QA helpers. `HARBOR_LANGFUSE_TASK` selects one task with a binary reward for both profiles. `HARBOR_LIVE_PROFILES` can point to a replacement catalog.

```sh
uv run --no-sync python scripts/pytest_guard.py run -- tests/benchmark_execution
uv run --no-sync python scripts/pytest_guard.py run -- \
  tests/integration/benchmark_execution/test_harbor_live.py \
  tests/integration/benchmark_execution/test_telemetry_live.py \
  tests/integration/benchmark_execution/test_langfuse_live.py
```

Live checks skip when their task settings are absent. Use the live checks for service readiness and compare the trial evidence alongside the contract suite.
