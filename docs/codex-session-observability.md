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
