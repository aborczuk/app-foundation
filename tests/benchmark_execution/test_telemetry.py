"""Verify the SDK lifecycle and W3C handoff used by task subprocesses."""

# ruff: noqa: E402

import json
import os
import subprocess
import sys
from asyncio import CancelledError

import pytest

pytest.importorskip("opentelemetry.sdk.trace", reason="requires the benchmark extra")

from opentelemetry.context import Context
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import format_span_id, format_trace_id, get_current_span

from benchmark_execution import telemetry


def test_task_context_propagates_to_a_python_child() -> None:
    """Start a real child span under the active task root in a fresh interpreter."""
    script = """
import json
import os

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import get_current_span

from benchmark_execution.telemetry import extract_trace_context

context = extract_trace_context(os.environ)
parent = get_current_span(context).get_span_context()
provider = TracerProvider()
with provider.get_tracer("child").start_as_current_span("work", context=context) as child:
    print(json.dumps([child.get_span_context().trace_id, parent.span_id, parent.is_remote]))
provider.shutdown()
"""
    with telemetry.benchmark_tracer() as tracer:
        with tracer.start_as_current_span("benchmark.task", context=Context()) as root:
            trace = root.get_span_context()
            assert telemetry.trace_environment() == {
                "TRACEPARENT": f"00-{format_trace_id(trace.trace_id)}-{format_span_id(trace.span_id)}-01",
            }
            child = subprocess.run(
                [sys.executable, "-c", script],
                env=os.environ | telemetry.trace_environment(), check=True, capture_output=True, text=True, timeout=10,
            )
    assert json.loads(child.stdout) == [trace.trace_id, trace.span_id, True]
    assert not get_current_span().get_span_context().is_valid


@pytest.mark.parametrize("headers", [{}, {"TRACEPARENT": "invalid"}])
def test_missing_or_invalid_header_ignores_ambient_context(headers: dict[str, str]) -> None:
    """Keep missing or malformed external context separate from the active local root."""
    with telemetry.benchmark_tracer() as tracer:
        with tracer.start_as_current_span("ambient"):
            assert not get_current_span(telemetry.extract_trace_context(headers)).get_span_context().is_valid


def test_cancel_ends_root_and_shuts_down_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """End open spans and invoke SDK cleanup even when a batch is cancelled."""
    provider = TracerProvider(shutdown_on_exit=False)
    exporter = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    shutdown = provider.shutdown
    ended = []

    def record_shutdown() -> None:
        """Read the spans just before the provider shuts down the exporter."""
        ended.extend(exporter.get_finished_spans())
        shutdown()

    monkeypatch.setattr(provider, "shutdown", record_shutdown)
    monkeypatch.setattr(telemetry, "TracerProvider", lambda **_: provider)
    with pytest.raises(CancelledError), telemetry.benchmark_tracer() as tracer:
        with tracer.start_as_current_span("benchmark.task"):
            raise CancelledError

    assert len(ended) == 1
    assert ended[0].end_time is not None
    assert not get_current_span().get_span_context().is_valid
