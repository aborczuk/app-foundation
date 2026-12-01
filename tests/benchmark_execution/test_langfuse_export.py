"""Check the Langfuse OTLP and score request contract with a simulated server."""

import json
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from benchmark_execution import langfuse_export
from benchmark_execution.models import BenchmarkResult, ComponentUsage, UsageTotals, VerifierResult

_TRACE = "1" * 32
_ROOT = "2" * 16
_START = 1_700_000_000_000_000_000


def _settings() -> langfuse_export.LangfuseSettings:
    """Configure an explicit endpoint with dummy project keys."""
    return langfuse_export.LangfuseSettings.from_environment({
        "LANGFUSE_BASE_URL": "https://example.invalid",
        "LANGFUSE_PUBLIC_KEY": "public-test",
        "LANGFUSE_SECRET_KEY": "secret-test",
    })


def _result(*, measure_usage: bool = True) -> BenchmarkResult:
    """Build one task with authoritative usage and a real-timing shape."""
    return BenchmarkResult(
        run_id="run", configuration_id="baseline", task_id="invoice", trace_id=_TRACE, wall_clock_seconds=5.0,
        verifier_result=VerifierResult(status="failed", rewards={"reward": Decimal("0")}),
        usage_totals=UsageTotals(input_tokens=20, output_tokens=0, cost_usd=Decimal("0.001")) if measure_usage
        else UsageTotals(),
        component_breakdown=(ComponentUsage(
            component="harbor", phase="agent_execution", source="harbor.trial_result",
            elapsed_seconds=2.0, started_at_unix_ns=_START + 1_000_000_000,
        ), ComponentUsage(component="missing-timer")),
        events=(),
    )


def _connection(monkeypatch: pytest.MonkeyPatch, statuses: tuple[int, ...]) -> list[MagicMock]:
    """Capture emitted HTTP requests without needing credentials or network access."""
    connections = []
    for status in statuses:
        connection = MagicMock()
        response = connection.getresponse.return_value
        response.status = status
        response.read.return_value = b"{}"
        connections.append(connection)
    monkeypatch.setattr(langfuse_export, "HTTPSConnection", MagicMock(side_effect=connections))
    return connections


def _attributes(span: dict) -> dict:
    """Return the typed OTLP attributes indexed by key."""
    return {item["key"]: item["value"] for item in span["attributes"]}


def test_export_attaches_codex_details_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep model and tool intervals on the benchmark trace without adding another usage total."""
    from benchmark_execution.codex_timings import CodexInterval, CodexTimings, CodexTurn

    first, _, second, _ = _connection(monkeypatch, (200, 202, 200, 202))
    timings = CodexTimings(intervals=(
        CodexInterval(kind="model", name="test-model", start_ms=_START // 1_000_000, duration_ms=100),
        CodexInterval(kind="tool", name="mcp__semble__search", start_ms=_START // 1_000_000 + 100,
                      duration_ms=65, input={"query": "total"}, output=["match"]),
    ), turns=(CodexTurn(turn_id="turn", input="Fix the total", output="Fixed"),))
    for _ in range(2):
        langfuse_export.export_result(_settings(), _result(), _ROOT, _START, timings=timings)
    payload = first.request.call_args.kwargs["body"]
    assert payload == second.request.call_args.kwargs["body"]
    root, agent, model, tool = json.loads(payload)["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert {span["traceId"] for span in (root, agent, model, tool)} == {_TRACE}
    assert model["parentSpanId"] == tool["parentSpanId"] == agent["spanId"]
    assert [model["name"], tool["name"]] == ["model: test-model", "mcp__semble__search"]
    assert int(tool["endTimeUnixNano"]) - int(tool["startTimeUnixNano"]) == 65_000_000
    assert json.loads(_attributes(root)["langfuse.observation.input"]["stringValue"]) == "Fix the total"
    assert json.loads(_attributes(root)["langfuse.observation.output"]["stringValue"]) == "Fixed"
    assert json.loads(_attributes(tool)["langfuse.observation.input"]["stringValue"]) == {"query": "total"}
    assert json.loads(_attributes(tool)["langfuse.observation.output"]["stringValue"]) == ["match"]
    assert "Fix the total" not in timings.model_dump_json() and "match" not in timings.model_dump_json()
    usage_field = "langfuse.observation.usage_details"
    assert [span for span in (root, agent, model, tool) if usage_field in _attributes(span)] == [agent]


def test_save_comparison_joins_bundles_and_displays_gaps(tmp_path: Path) -> None:
    """Save a matched pair with trace links, timings, and visible coverage gaps."""
    from benchmark_execution.codex_timings import CodexInterval, CodexTimings, save_codex_timings
    from benchmark_execution.comparison import save_comparison

    base = _result()
    variant = base.model_copy(update={"configuration_id": "foundation", "trace_id": "b" * 32})
    for result in (base, variant):
        bundle = tmp_path / result.run_id / result.configuration_id / result.task_id / "result.json"
        bundle.parent.mkdir(parents=True)
        bundle.write_text(result.model_dump_json(), encoding="utf-8")
    save_codex_timings(tmp_path / variant.run_id / variant.configuration_id / variant.task_id, CodexTimings(intervals=(
        CodexInterval(kind="tool", name="<unsafe>", start_ms=1000, duration_ms=65),
    )))

    report = save_comparison(tmp_path, base.run_id, base.task_id, "baseline", "foundation",
                             "http://127.0.0.1:3000/project/codex-sessions")
    contents = report.read_text(encoding="utf-8")
    assert all(f"/traces/{result.trace_id}" in contents for result in (base, variant))
    assert "0.065 s" in contents and "&lt;unsafe&gt;" in contents
    assert "Timing evidence unavailable" in contents and "No model response timing" in contents
    assert "Verifier status" in contents and "Input tokens (all)" in contents


def test_export_joins_trace_and_verifier_scores(monkeypatch: pytest.MonkeyPatch) -> None:
    """Send one correlated trace and a batch of scores using the v4 public contract."""
    trace_http, score_http = _connection(monkeypatch, (200, 202))
    langfuse_export.export_result(_settings(), _result(), _ROOT, _START, "test-model")

    method, path = trace_http.request.call_args.args
    headers = trace_http.request.call_args.kwargs["headers"]
    assert (method, path) == ("POST", "/api/public/otel/v1/traces")
    assert headers["Authorization"] == "Basic cHVibGljLXRlc3Q6c2VjcmV0LXRlc3Q="
    assert headers["x-langfuse-ingestion-version"] == "4"
    body = json.loads(trace_http.request.call_args.kwargs["body"])
    root, generation = body["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert root["spanId"] == _ROOT and root["traceId"] == generation["traceId"] == _TRACE
    assert generation["parentSpanId"] == _ROOT and generation["spanId"] != _ROOT
    assert int(root["endTimeUnixNano"]) - int(root["startTimeUnixNano"]) == 5_000_000_000
    assert int(generation["endTimeUnixNano"]) - int(generation["startTimeUnixNano"]) == 2_000_000_000
    assert _attributes(root)["benchmark.verifier.status"]["stringValue"] == "failed"
    assert {_attributes(span)["langfuse.environment"]["stringValue"] for span in (root, generation)} == {
        "harbor-benchmark"
    }
    assert _attributes(generation)["langfuse.trace.metadata.configuration_id"]["stringValue"] == "baseline"
    usage_field = "langfuse.observation.usage_details"
    assert usage_field not in _attributes(root)
    assert json.loads(_attributes(generation)[usage_field]["stringValue"]) == {"input": 20, "output": 0}

    assert score_http.request.call_args.args == ("POST", "/api/public/scores")
    scores = json.loads(score_http.request.call_args.kwargs["body"])
    assert {(item["name"], item["dataType"], item["value"], item["traceId"]) for item in scores} == {
        ("verifier.status", "CATEGORICAL", "failed", _TRACE),
        ("verifier.reward", "NUMERIC", 0.0, _TRACE),
    }
    assert all(item["timestamp"] and item["id"] for item in scores)
    assert trace_http.close.called and score_http.close.called


def test_export_keeps_unknown_usage_absent_and_reports_rejection(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unobserved token count stays absent and a rejected score surfaces a safe reason."""
    trace_http, _ = _connection(monkeypatch, (200, 401))
    with pytest.raises(langfuse_export.LangfuseExportError, match="scores_http_401"):
        langfuse_export.export_result(_settings(), _result(measure_usage=False), _ROOT, _START, "test-model")
    body = trace_http.request.call_args.kwargs["body"]
    assert b"langfuse.observation.usage_details" not in body
    assert b"langfuse.observation.cost_details" not in body


def test_retry_persisted_export_sends_only_unaccepted_batches(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """Avoid sending an accepted OTLP batch again after scores fail or the export is retried."""
    trace, rejected_scores, accepted_scores = _connection(monkeypatch, (200, 503, 202))
    with pytest.raises(langfuse_export.LangfuseExportError, match="scores_http_503"):
        langfuse_export.export_result(_settings(), _result(), _ROOT, _START, receipt_dir=tmp_path)
    for _ in range(2):
        langfuse_export.export_result(_settings(), _result(), _ROOT, _START, receipt_dir=tmp_path)

    trace.request.assert_called_once()
    rejected_scores.request.assert_called_once()
    accepted_scores.request.assert_called_once()


def test_export_stops_after_trace_rejection(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avoid sending scores if the trace was rejected outright or partially."""
    (trace_http,) = _connection(monkeypatch, (200,))
    trace_http.getresponse.return_value.read.return_value = b'{"partialSuccess":{"rejectedSpans":"1"}}'
    with pytest.raises(langfuse_export.LangfuseExportError, match="trace_partial_rejection"):
        langfuse_export.export_result(_settings(), _result(), _ROOT, _START, "test-model")


def test_score_partial_rejection_is_reported_without_server_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """A partially accepted score batch remains a reportable export failure."""
    _, score_http = _connection(monkeypatch, (200, 207))
    with pytest.raises(langfuse_export.LangfuseExportError, match="scores_partial_rejection"):
        langfuse_export.export_result(_settings(), _result(), _ROOT, _START)
    score_http.getresponse.return_value.read.assert_not_called()


def test_settings_require_https_or_local_http_and_keep_keys_out_of_repr() -> None:
    """Require an explicit secure endpoint and avoid serializing credentials for diagnostics."""
    assert "secret-test" not in repr(_settings())
    env = {"LANGFUSE_PUBLIC_KEY": "public-test", "LANGFUSE_SECRET_KEY": "secret-test"}
    with pytest.raises(langfuse_export.LangfuseExportError, match="configuration_missing"):
        langfuse_export.LangfuseSettings.from_environment(env)
    with pytest.raises(langfuse_export.LangfuseExportError, match="configuration_invalid"):
        langfuse_export.LangfuseSettings.from_environment(env | {"LANGFUSE_BASE_URL": "http://example.invalid"})
    local = langfuse_export.LangfuseSettings.from_environment(env | {"LANGFUSE_BASE_URL": "http://127.0.0.1:3000"})
    assert local.endpoint.hostname == "127.0.0.1"


def test_settings_refuse_conflicting_or_nonprivate_destinations() -> None:
    """Prevent either alias from redirecting a private benchmark export."""
    private = "http://127.0.0.1:3000"
    env = {
        "LANGFUSE_PUBLIC_KEY": "public-test",
        "LANGFUSE_SECRET_KEY": "secret-test",
        "LANGFUSE_PRIVATE_BASE_URL": private,
    }
    with pytest.raises(langfuse_export.LangfuseExportError, match="configuration_missing"):
        langfuse_export.LangfuseSettings.from_environment(env)
    with pytest.raises(langfuse_export.LangfuseExportError, match="configuration_conflict"):
        langfuse_export.LangfuseSettings.from_environment(
            env | {"LANGFUSE_BASE_URL": private, "LANGFUSE_HOST": "https://example.invalid"}
        )
    with pytest.raises(langfuse_export.LangfuseExportError, match="configuration_not_private"):
        langfuse_export.LangfuseSettings.from_environment(env | {"LANGFUSE_BASE_URL": "https://example.invalid"})
    settings = langfuse_export.LangfuseSettings.from_environment(
        env | {"LANGFUSE_BASE_URL": private, "LANGFUSE_HOST": private + "/"}
    )
    assert settings.endpoint.geturl() == private
