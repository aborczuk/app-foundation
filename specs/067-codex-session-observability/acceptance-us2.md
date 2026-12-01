# User story 2 live acceptance evidence

On 2026-12-01, the private project at `http://127.0.0.1:3000` returned three passing checks from `uv run --no-sync python scripts/pytest_guard.py run -- specs/067-codex-session-observability/.speckit/acceptance-tests/story-2.py` both before and after restarting the Compose `langfuse-web` and `langfuse-worker` services.

The saved dashboard ID was `cmx4vc8s20005pi07ivk7grdq` before and after restart. The trace ID was `4c95ed9252f92cf1470d575954a24341`; its captured tool output includes the failed tasking completion identified by `run_20261201T185559Z_067:tasking`, its phase, duration, exit code and `artifact_not_created` outcome. The checks also retrieved two historical ordinary sessions and filtered them by source environment.

In the local UI, the **Codex Session Observability** dashboard displayed tool usage, latency and model usage after restart. Its built-in **Env** selector offered `default` and `harbor-benchmark`; deselecting the benchmark environment changed the active selection to `default`, after which both were restored. From the dashboard, opening **Tracing** and selecting the matching turn opened the trace above. The workflow result is in tool output, rather than a separately named workflow span. Some model observations do not have a reported duration.
