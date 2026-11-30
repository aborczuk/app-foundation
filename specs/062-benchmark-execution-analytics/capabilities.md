# Benchmark runtime capability inventory

## Runtime and dependency pins

| Component | Verified interface |
| --- | --- |
| Harbor `0.27.0` | `harbor run --config` owns job dispatch and `--print-config` resolves the job without launching it. `harbor.models.job.config.JobConfig` exposes task paths, agent options, Docker environment, artifact settings, concurrency and timeout controls. |
| Codex | Host CLI `0.171.0-alpha.13.2` exposes `codex exec --json`. Harbor's `harbor.agents.installed.codex.Codex.install` installs a separate CLI inside the task environment via npm. Pin the released `0.171.0` with an agent `version` option. `Codex.run` launches the configured model with JSON event output and accepts `reasoning_effort`. |
| Docker | Client `29.3.1` was present on the arm64 host. `docker info` reported an unavailable daemon socket during inventory. The upstream benchmark images are linux/amd64. |
| OpenTelemetry | `uv sync --locked --extra benchmark` selects the API, SDK and OTLP/HTTP exporter at `1.27.0`. This release's protobuf range preserves the CodeGraphContext lock at `0.6.13` with protobuf `3.20.3`. |
| Langfuse | Langfuse documents OTLP/HTTP trace ingestion with project-key Basic Auth and the `x-langfuse-ingestion-version: 4` header for timely lookup. The public Scores API can associate a verifier score with a trace ID. Deployment version, credentials, ingestion and lookup remain unverified. [API reference](https://api.reference.langfuse.com/api) |

Install the separate Harbor CLI with `uv tool install harbor==0.27.0`. Harbor `0.27.0` requires Rich `>=14.1.0`, while app-foundation's dependency range ends below 14. The benchmark adapter can invoke Harbor through its CLI and read artifacts rather than importing it into the project interpreter. The Codex version pin is a package release. Container installation remains a live runtime check. [Codex release](https://github.com/openai/codex/releases/tag/rust-v0.171.0)

## Dataset provenance

The official dataset inventory supports the SWE-bench Pro V2 follow-up. Feature 062 acceptance uses a user-provided Harbor task.

The official public SWE-bench Pro V2 dataset has 642 Harbor task directories under `v2/tasks/` at Scale's release revision `66f92766bba642462d4bbe5479e83f91f9211862`. Pass the chosen directory to Harbor by local path. Each directory defines the base image, instruction, timeouts and verifier. Harbor's package registry returned 731-task Pro entries and community 51-task subset entries. Use the pinned upstream source for full V2 selection. The publisher's leaderboard also requires its locked network protocol and pristine patch replay. Treat local results as configuration comparisons unless those conditions are verified. [Dataset release and protocol](https://github.com/scaleapi/SWE-bench_Pro-os/blob/66f92766bba642462d4bbe5479e83f91f9211862/v2/README.md)

## Evidence sources and gaps

| Signal | Source and limitations |
| --- | --- |
| Task outcome, phase timings and exceptions | `harbor.models.trial.result.TrialResult` exposes task identity, timestamps, setup and execution phases, exception metadata, and `VerifierResult.rewards`. Parse the verifier reward according to the selected task. A missing reward alone leaves the outcome unknown. |
| Tokens and cost | Harbor `AgentContext` has optional input, cached input and output counts, model usage and `cost_usd`. Codex JSON events can supply token counts and tool event evidence. Harbor may estimate cost from pricing. Keep that provenance, represent unavailable values as unknown, and avoid adding overlapping Codex and Harbor counts. |
| Tool, retry and workflow attribution | Use explicit Codex events and instrumented Speckit, edit, QA and research-tool boundaries. The inventory established no complete Codex-to-MCP trace propagation and no per-tool token allocation. Measure those boundaries in the live integration. |
| Trace correlation and export | The intended task owner is the benchmark coordinator. Create one SDK root context per task, propagate W3C `traceparent` at supported process boundaries and correlate the local bundle with the export ID. Expiration or hard termination can leave incomplete telemetry. |

## Readiness, reuse and cold start

The config probe resolved Docker, two concurrent trials, Codex `0.171.0`, and `openai/gpt-6.2-sol` with medium reasoning. It exercised configuration only. Runtime model selection is profile-owned. The hosted provider owns model device and numerical precision. The Docker host runs the CLI and verifier and must support the selected task image's architecture.

1. Check `harbor --version`, the locked benchmark extra, and `docker info` for daemon readiness.
2. Resolve one user-provided Harbor task and confirm image architecture, model access, timeout and verifier settings with `harbor run --print-config`.
3. Warm with one isolated live trial before enabling parallel execution. Check its verifier artifact, resolved Codex version and any requested Langfuse trace lookup.

Cold startup includes image pull or build, container creation, agent installation and the first provider call. Local image layers can be cached. Treat agent process, telemetry context and output directory as task-scoped. Warm and cold timings, actual model usage, live verifier outcomes and Langfuse export were outside this inventory probe.
