"""Own SDK traces for a benchmark batch and propagate W3C context to its children."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from opentelemetry.context import Context
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import Tracer
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

_PROPAGATOR = TraceContextTextMapPropagator()


@contextmanager
def benchmark_tracer() -> Iterator[Tracer]:
    """Own and shut down one local SDK provider per batch without replacing the global provider."""
    provider = TracerProvider(shutdown_on_exit=False)
    try:
        yield provider.get_tracer("app-foundation.benchmark")
    finally:
        provider.shutdown()


def trace_environment() -> dict[str, str]:
    """Encode only the active W3C trace headers for a process environment."""
    carrier: dict[str, str] = {}
    _PROPAGATOR.inject(carrier)
    return {name.upper(): value for name, value in carrier.items()}


def extract_trace_context(environment: Mapping[str, str]) -> Context:
    """Read process trace headers without inheriting a caller's unrelated context."""
    carrier = {name: environment[name.upper()] for name in _PROPAGATOR.fields if name.upper() in environment}
    return _PROPAGATOR.extract(carrier, context=Context())
