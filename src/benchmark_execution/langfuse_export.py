"""Publish benchmark measurements to the Langfuse v4 public ingestion APIs."""

import base64
import fcntl
import json
import os
import sys
from collections.abc import Mapping
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from pathlib import Path
from typing import Any
from urllib.parse import SplitResult, urlsplit

from benchmark_execution.codex_timings import BUNDLE_ENV, CodexTimings, collect_codex_timings, save_codex_timings
from benchmark_execution.models import BenchmarkResult, ComponentUsage, UsageTotals

_NANOSECONDS = 1_000_000_000
LANGFUSE_ENV_KEYS = (
    "LANGFUSE_BASE_URL", "LANGFUSE_HOST", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY",
    "LANGFUSE_PRIVATE_BASE_URL", BUNDLE_ENV,
)


class LangfuseExportError(RuntimeError):
    """An export failure described by a safe, bounded reason code."""


@dataclass(frozen=True)
class LangfuseSettings:
    """Explicit destination and private project credentials for one export."""

    endpoint: SplitResult
    public_key: str = field(repr=False)
    secret_key: str = field(repr=False)

    @classmethod
    def from_environment(cls, env: Mapping[str, str]) -> "LangfuseSettings":
        """Load a configured HTTPS endpoint or a local HTTP deployment."""
        base_url = env.get("LANGFUSE_BASE_URL")
        host = env.get("LANGFUSE_HOST")
        private_url = env.get("LANGFUSE_PRIVATE_BASE_URL")
        url = base_url or host
        public_key = env.get("LANGFUSE_PUBLIC_KEY")
        secret_key = env.get("LANGFUSE_SECRET_KEY")
        if not url or not public_key or not secret_key:
            raise LangfuseExportError("configuration_missing")
        if base_url and host and base_url.rstrip("/") != host.rstrip("/"):
            raise LangfuseExportError("configuration_conflict")
        if private_url is not None and (not private_url or url.rstrip("/") != private_url.rstrip("/")):
            raise LangfuseExportError("configuration_not_private")
        try:
            endpoint = urlsplit(url)
            port = endpoint.port
        except ValueError:
            raise LangfuseExportError("configuration_invalid") from None
        secure = endpoint.scheme == "https"
        local_http = endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
        if private_url is not None and not local_http:
            raise LangfuseExportError("configuration_not_private")
        if (
            not (secure or local_http) or not endpoint.hostname or endpoint.username is not None
            or endpoint.query or endpoint.fragment or port == 0
        ):
            raise LangfuseExportError("configuration_invalid")
        return cls(endpoint, public_key, secret_key)


def _post(settings: LangfuseSettings, path: str, payload: Any, operation: str) -> None:
    """Send one bounded request without redirects or remote text in diagnostics."""
    endpoint = settings.endpoint
    connection_type = HTTPSConnection if endpoint.scheme == "https" else HTTPConnection
    connection = connection_type(endpoint.hostname or "", endpoint.port, timeout=3)
    credentials = f"{settings.public_key}:{settings.secret_key}".encode()
    headers = {"Authorization": f"Basic {base64.b64encode(credentials).decode()}", "Content-Type": "application/json"}
    if operation == "trace":
        headers["x-langfuse-ingestion-version"] = "4"
    try:
        body = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode()
        connection.request("POST", endpoint.path.rstrip("/") + path, headers=headers, body=body)
        response = connection.getresponse()
        if response.status == 207 and operation == "scores":
            raise LangfuseExportError("scores_partial_rejection")
        accepted = {200} if operation == "trace" else {202}
        if response.status not in accepted:
            raise LangfuseExportError(f"{operation}_http_{response.status}")
        if operation == "trace":
            _check_trace_response(response.read(16_385))
    except (OSError, HTTPException, ValueError):
        raise LangfuseExportError(f"{operation}_request_failed") from None
    finally:
        connection.close()


def _check_trace_response(body: bytes) -> None:
    """Recognize OTLP partial rejection without retaining the server message."""
    if not body:
        return
    if len(body) > 16_384:
        raise LangfuseExportError("trace_response_invalid")
    response = json.loads(body)
    if not isinstance(response, dict):
        raise LangfuseExportError("trace_response_invalid")
    partial = response.get("partialSuccess")
    if isinstance(partial, dict) and partial.get("rejectedSpans") not in (None, 0, "0"):
        raise LangfuseExportError("trace_partial_rejection")


def _span(trace_id: str, span_id: str, name: str, start_ns: int, duration: float,
          attributes: dict[str, str]) -> dict[str, Any]:
    """Encode measured wall timestamps and string attributes as OTLP JSON."""
    return {
        "traceId": trace_id,
        "spanId": span_id,
        "name": name,
        "kind": 1,
        "startTimeUnixNano": str(start_ns),
        "endTimeUnixNano": str(start_ns + round(duration * _NANOSECONDS)),
        "attributes": [{"key": key, "value": {"stringValue": value}} for key, value in attributes.items()],
    }


def _usage_attributes(totals: UsageTotals, model: str | None) -> dict[str, str]:
    """Attach authoritative totals once to the aggregate agent execution interval."""
    attributes = {"langfuse.observation.type": "generation"}
    if model:
        attributes["langfuse.observation.model.name"] = model
    usage = {key: value for key, value in {"input": totals.input_tokens, "output": totals.output_tokens}.items()
             if value is not None}
    if usage:
        attributes["langfuse.observation.usage_details"] = json.dumps(usage)
    if totals.cached_input_tokens is not None:
        attributes["benchmark.cached_input_tokens"] = str(totals.cached_input_tokens)
    if totals.cost_usd is not None:
        attributes["langfuse.observation.cost_details"] = json.dumps({"total": float(totals.cost_usd)})
    return attributes


def _component_attributes(component: ComponentUsage) -> dict[str, str]:
    """Retain the component identity and provenance alongside its measured time."""
    return {key: value for key, value in {
        "benchmark.component": component.component,
        "benchmark.phase": component.phase,
        "benchmark.source": component.source,
    }.items() if value is not None}


def _trace_payload(result: BenchmarkResult, trace_id: str, root_span_id: str,
                   started_at_ns: int, model: str | None, timings: CodexTimings) -> dict[str, Any]:
    """Encode the task root and observed component intervals under one trace ID."""
    metadata = {
        "langfuse.environment": "harbor-benchmark",
        "langfuse.trace.name": "benchmark.task",
        "langfuse.session.id": result.run_id,
        "langfuse.trace.metadata.run_id": result.run_id,
        "langfuse.trace.metadata.task_id": result.task_id,
        "langfuse.trace.metadata.configuration_id": result.configuration_id,
    }
    root_attributes = metadata | {"benchmark.verifier.status": result.verifier_result.status}
    for field_name in ("input", "output"):
        content = [{"turn_id": turn.turn_id, field_name: getattr(turn, field_name)}
                   for turn in timings.turns if getattr(turn, field_name) is not None]
        if content:
            root_attributes[f"langfuse.observation.{field_name}"] = json.dumps(
                content[0][field_name] if len(timings.turns) == 1 else content)
    root = _span(trace_id, root_span_id, "benchmark.task", started_at_ns, result.wall_clock_seconds, root_attributes)
    spans = [root]
    agent_span_id = None
    for index, component in enumerate(result.component_breakdown):
        if component.started_at_unix_ns is None or component.elapsed_seconds is None:
            continue
        attributes = metadata | _component_attributes(component)
        span_id = sha256(f"{trace_id}:component:{index}".encode()).hexdigest()[:16]
        if component.component == "harbor" and component.phase == "agent_execution" and agent_span_id is None:
            attributes.update(_usage_attributes(result.usage_totals, model))
            agent_span_id = span_id
        child = _span(trace_id, span_id, component.phase or component.component, component.started_at_unix_ns,
                      component.elapsed_seconds, attributes)
        child["parentSpanId"] = root_span_id
        spans.append(child)
    for index, timing in enumerate(timings.intervals):
        if timing.duration_ms is None:
            continue
        span_id = sha256(f"{trace_id}:rollout:{index}".encode()).hexdigest()[:16]
        is_model = timing.kind == "model"
        attributes = metadata | {
            "langfuse.observation.type": "span" if is_model else "tool",
            "langfuse.observation.metadata.timing_source": "codex_rollout_estimate" if is_model else "codex_rollout",
        }
        if timing.tokens is not None:
            attributes.update({f"langfuse.observation.metadata.{key}": str(value)
                               for key, value in timing.tokens.model_dump().items()})
        for field_name, content in (("input", timing.input), ("output", timing.output)):
            if content is not None:
                attributes[f"langfuse.observation.{field_name}"] = json.dumps(content)
        detail = _span(trace_id, span_id, f"model: {timing.name}" if is_model else timing.name,
                       timing.start_ms * 1_000_000, timing.duration_ms / 1000, attributes)
        detail["parentSpanId"] = agent_span_id or root_span_id
        spans.append(detail)
    profile_tag = {"key": "langfuse.trace.tags", "value": {"arrayValue": {"values": [
        {"stringValue": f"benchmark-profile:{result.configuration_id}"},
    ]}}}
    for span in spans:
        span["attributes"].append(profile_tag)
    return {"resourceSpans": [{"scopeSpans": [{"scope": {"name": "benchmark_execution"}, "spans": spans}]}]}


def _scores(result: BenchmarkResult, trace_id: str, finished_at_ns: int) -> list[dict[str, Any]]:
    """Create idempotent verifier scores that reference the existing task trace."""
    timestamp = datetime.fromtimestamp(finished_at_ns / _NANOSECONDS, UTC).isoformat()
    verifier = result.verifier_result
    values: list[tuple[str, str, str | float]] = [("verifier.status", "CATEGORICAL", verifier.status)]
    values.extend((f"verifier.{name}", "NUMERIC", float(value)) for name, value in verifier.rewards.items())
    return [{
        "id": sha256(f"{trace_id}:{name}:{kind}".encode()).hexdigest()[:32],
        "traceId": trace_id,
        "timestamp": timestamp,
        "name": name,
        "dataType": kind,
        "value": value,
    } for name, kind, value in values]


def export_result(settings: LangfuseSettings, result: BenchmarkResult, root_span_id: str,
                  started_at_ns: int, model: str | None = None, *, timings: CodexTimings | None = None,
                  receipt_dir: Path | None = None) -> None:
    """Publish one persisted task's telemetry and verifier outcomes under its W3C trace ID."""
    trace_id = result.trace_id
    if not trace_id:
        raise LangfuseExportError("trace_identity_missing")
    finished_at_ns = started_at_ns + round(result.wall_clock_seconds * _NANOSECONDS)
    batches = (
        ("trace", "/api/public/otel/v1/traces",
         _trace_payload(result, trace_id, root_span_id, started_at_ns, model, timings or CodexTimings())),
        ("scores", "/api/public/scores", _scores(result, trace_id, finished_at_ns)),
    )
    destination = sha256(json.dumps([settings.endpoint.geturl(), settings.public_key, trace_id]).encode()).hexdigest()
    receipt = receipt_dir / f".langfuse-{destination}.receipt" if receipt_dir is not None else None
    with receipt.open("a+", encoding="utf-8") if receipt is not None else nullcontext() as delivered:
        accepted: set[str] = set()
        if delivered is not None:
            fcntl.flock(delivered.fileno(), fcntl.LOCK_EX)
            delivered.seek(0)
            accepted = set(delivered.read().splitlines())
        for kind, path, payload in batches:
            if kind in accepted:
                continue
            _post(settings, path, payload, kind)
            if delivered is not None:
                delivered.write(f"{kind}\n")
                delivered.flush()
                os.fsync(delivered.fileno())


def _main(bundle: Path, root_span_id: str, started_at_ns: str, model: str) -> None:
    """Read a saved task bundle and report only the isolated worker's status code."""
    try:
        settings = LangfuseSettings.from_environment(os.environ)
        result = BenchmarkResult.model_validate_json(bundle.read_bytes())
        private = os.environ.get("LANGFUSE_PRIVATE_BASE_URL") is not None
        timings = collect_codex_timings(bundle.parent) if private else None
        if timings is not None:
            save_codex_timings(bundle.parent, timings)
        export_result(settings, result, root_span_id, int(started_at_ns), model,
                      timings=timings, receipt_dir=bundle.parent)
    except LangfuseExportError as error:
        print(error)
    except (OSError, ValueError):
        print("bundle_invalid")
    else:
        print("accepted")


if __name__ == "__main__":
    _main(Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4])
