# Private Codex session observability

## Deployment and access

`config/langfuse/docker-compose.yml` runs Langfuse 4.88.0 web and worker, PostgreSQL, ClickHouse, Redis and MinIO locally. The application is at <http://localhost:3000>; MinIO's API is at `localhost:9090`. Both published ports bind to loopback. Database and queue ports are only on the Compose network. The Compose project owns five named volumes, which survive container replacement and ordinary restarts. The OSS application's telemetry is disabled. Langfuse may still check for updates; do not treat the telemetry setting as an egress firewall.

The operator supplies `POSTGRES_PASSWORD`, `SALT`, `ENCRYPTION_KEY` (64 hexadecimal characters), `CLICKHOUSE_PASSWORD`, `REDIS_AUTH`, `MINIO_ROOT_PASSWORD`, and `NEXTAUTH_SECRET` in `config/langfuse/.env.local`. Use long random hexadecimal values, so the PostgreSQL URL and Redis command need no escaping. This file is ignored by Git; restrict it to the operator (`chmod 600`) and keep a separate secure backup. Losing the encryption key can make stored encrypted settings unreadable. Never commit it or send it with traces.

Optional `LANGFUSE_INIT_ORG_ID`, `LANGFUSE_INIT_ORG_NAME`, `LANGFUSE_INIT_PROJECT_ID`, `LANGFUSE_INIT_PROJECT_NAME`, `LANGFUSE_INIT_PROJECT_PUBLIC_KEY`, `LANGFUSE_INIT_PROJECT_SECRET_KEY`, `LANGFUSE_INIT_USER_EMAIL`, `LANGFUSE_INIT_USER_NAME` and `LANGFUSE_INIT_USER_PASSWORD` initialize the first organization, project, API keys and administrator on first startup. Generate distinct random project keys with `pk-lf-` and `sk-lf-` prefixes and a strong administrator password. The initial values do not reset existing data. Sign in with the initialized email and password, or create the first user and project through the UI if initialization was omitted. Manage project access and additional keys in the private project's settings.

Start from the repository root:

```text
docker compose --env-file config/langfuse/.env.local -f config/langfuse/docker-compose.yml up -d
curl -sS http://localhost:3000/api/public/health
docker compose --env-file config/langfuse/.env.local -f config/langfuse/docker-compose.yml ps
```

Wait for the four infrastructure health checks and the web health endpoint; container startup alone is not readiness. Web and worker own request handling and asynchronous ingestion respectively. The web endpoint can be ready before a freshly submitted observation appears; query the project's observations before declaring ingestion successful. The first start can be slower while images download and database migrations run. For startup errors, inspect the web and worker Compose logs without publishing credentials.

Without a project retention policy, Langfuse retains event data indefinitely. Check available disk space and configure retention in project settings if supported by the deployed edition. Traces can contain full transcripts and tool output, so protect local access, backups, and API credentials accordingly.

## Activate the pinned Codex hook

Start the private Langfuse stack and verify its health before activating the hook. From the repository root, build and register the plugin from the official Langfuse Codex 0.4.3 bundle.

```text
uv run --no-sync python config/langfuse/build_codex_plugin.py ~/.codex/plugins/cache/codex-observability-plugin/tracing/0.4.3/dist/index.mjs
codex plugin marketplace add ./config/langfuse/.codex-marketplace
codex plugin add private-tracing@app-foundation-local
```

The builder checks both bundle hashes and creates a machine-local marketplace. Keep its directory in place. The patched version is `0.4.3+appfoundation.2`. It reads newer Codex MCP completion records with their input, output and actual start and end timestamps. Retain the published source bundle to reproduce the pin or extract the same bundle from the published `@langfuse/codex-observability-plugin@0.4.3` package.

Disable the stock `tracing@codex-observability-plugin` plugin before enabling ongoing capture. Reload Codex and review the pinned **Saving Codex trace to private Langfuse** Stop hook in `/hooks`. Codex runs the hook once after each completed turn with the rollout path on stdin. Confirm `node --version` works for the client launching the hook. The tested CLI used Node v25.8.1. Codex selects the session model and runs the tools. The hook starts a short-lived Node process per turn to parse and export the rollout. It has no model or model warmup of its own.

Create `langfuse-private.json` in your Codex profile (`$CODEX_HOME`, or `~/.codex` by default) with mode `0600`. Supply the private project's API keys and set `enabled` when ready to capture sessions using that profile.

```json
{
  "enabled": true,
  "base_url": "http://127.0.0.1:3000",
  "public_key": "<private project public key>",
  "secret_key": "<private project secret key>"
}
```

The pinned hook reads only this profile for activation, credentials and destination. It accepts the local Langfuse endpoint on port 3000 and sends requests to `127.0.0.1`. A missing profile, an invalid or conflicting destination, or an upload failure produces a `[langfuse-private]` Codex warning while the turn finishes normally. An explicitly disabled profile stays quiet. After activation, run a synthetic session with shell and MCP calls, resume it, and verify two turn traces under the same session in the local project. See the feature evidence for the current Desktop and CLI checkpoint status.

## Saved dashboard and workflow steps

Run `uv run --no-sync python config/langfuse/dashboard.py` to create or update the versioned dashboard in the initialized private project. The command prints its dashboard ID. Open Dashboards in the project and select **Codex Session Observability** to inspect historical usage, timing and tool activity. Select a trace to inspect its observations and tool outputs. Filter the environment to distinguish ordinary sessions from `harbor-benchmark` runs.

Speckit driver JSON step results include a correlation ID, phase, operation, duration and outcome. Search the tool output for the run ID to connect a driver step to its trace. Model latency and reasoning-token counts describe reported observations and do not measure internal thinking time.

In a same-workflow check on 2026-12-01, native Codex OpenTelemetry exported diagnostic spans and logs to a temporary loopback receiver, while the Langfuse hook captured the Codex turn and its tool output in the private project. Native spans included session identifiers on some events, but their trace IDs were separate from the hook trace; the tested diagnostic span did not contain the Speckit run ID or step result. Use the run ID in the captured tool output for the workflow correlation. Native diagnostics and hook observations have overlapping coverage and cannot be counted as independent tool calls without a reliable deduplication key. The temporary native receiver was only used for this comparison; this setup does not enable a second native export into Langfuse.

## Consistent backup and restore

Stop ingestion and the full stack before copying volumes so PostgreSQL, ClickHouse, Redis and object storage are mutually consistent. Back up all five `codex-observability_*` volumes (`postgres_data`, `clickhouse_data`, `clickhouse_logs`, `minio_data`, `redis_data`) together with the Compose file and the separately protected `.env.local`. Use an encrypted backup location; these files contain session data and secrets. Do not rely on a Docker container's writable layer.

For each volume, use a pinned helper image already available locally to archive its contents (the example uses `alpine:3.20`; pull and pin its digest for a production backup policy):

```text
docker compose --env-file config/langfuse/.env.local -f config/langfuse/docker-compose.yml stop
docker run --rm -v codex-observability_postgres_data:/source:ro -v /absolute/private/backup:/backup alpine:3.20 tar -czf /backup/postgres_data.tar.gz -C /source .
docker compose --env-file config/langfuse/.env.local -f config/langfuse/docker-compose.yml up -d
```

Repeat the archive command for each of the other four names while the stack is stopped, substituting both the volume and archive name, then restart. Do not restart between archives. Restore each archive to a new, empty volume using `docker run --rm -v NEW_VOLUME:/target -v /absolute/private/backup:/backup:ro alpine:3.20 tar -xzf /backup/NAME.tar.gz -C /target`; do not overwrite the active volumes. Start an isolated copy of the Compose file with a distinct project name and nonconflicting loopback ports and matching `NEXTAUTH_URL` and media endpoint. Supply the original secrets. Verify the same known trace and observation through that copy's authenticated observations API and UI before treating the backup as restorable. A restored copy contains the same private data and credentials and must be protected equivalently.

On 2026-12-01, a synthetic trace `2ea9f5e51ac34f7ab392c398f68ea080`, observation `f0fab7e135f1416c`, was queried successfully through the original project after restart and an independently restored project on `localhost:3001`. The restore was made from stopped volume archives, not from a live copy.
