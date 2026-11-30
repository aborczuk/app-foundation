"""Measure task-level Codex usage once using pinned Harbor and Codex evidence."""

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from benchmark_execution.codex_events import CODEX_EVENT_SOURCE, iter_event_objects
from benchmark_execution.models import UsageField, UsageSource, UsageTotals

TokenField = Literal["input_tokens", "cached_input_tokens", "output_tokens"]
_HARBOR_TOKEN_FIELDS: dict[TokenField, str] = {
    "input_tokens": "n_input_tokens",
    "cached_input_tokens": "n_cache_tokens",
    "output_tokens": "n_output_tokens",
}


def _token_count(value: object) -> int | None:
    """Accept only nonnegative integer token counters with explicit values."""
    return value if type(value) is int and value >= 0 else None


def _codex_turn_totals(artifact: Path) -> dict[TokenField, int | None]:
    """Sum each complete sequential turn once, leaving partial captures unknown."""
    pending = False
    totals: dict[TokenField, int | None] = {}
    for event in iter_event_objects(artifact):
        event_type = event.get("type")
        if event_type == "turn.failed" or (event_type == "turn.started" and pending):
            return {}
        if event_type == "turn.started":
            pending = True
        elif event_type == "turn.completed" and pending:
            pending = False
            usage = event.get("usage")
            for field in _HARBOR_TOKEN_FIELDS:
                value = _token_count(usage.get(field)) if isinstance(usage, dict) else None
                previous = totals.get(field, 0)
                totals[field] = previous + value if previous is not None and value is not None else None
    return {} if pending else totals


def _estimated_usd(value: object) -> Decimal | None:
    """Read the Harbor pricing estimate without inferring a charge or substituting zero."""
    if type(value) not in (str, int, float, Decimal):
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() and amount >= 0 else None


def collect_usage(artifact: Path, agent_result: Mapping[str, object] | None) -> UsageTotals:
    """Prefer Harbor totals per counter and fill gaps from complete Codex turns."""
    harbor = agent_result or {}
    tokens: dict[TokenField, int | None] = {}
    provenance: dict[UsageField, UsageSource] = {}
    for field, name in _HARBOR_TOKEN_FIELDS.items():
        count = _token_count(harbor.get(name))
        tokens[field] = count
        if count is not None:
            provenance[field] = "harbor.agent_result"
    if any(count is None for count in tokens.values()):
        for field, fallback in _codex_turn_totals(artifact).items():
            if tokens[field] is None and fallback is not None:
                tokens[field] = fallback
                provenance[field] = CODEX_EVENT_SOURCE

    input_tokens, cached = tokens["input_tokens"], tokens["cached_input_tokens"]
    if input_tokens is not None and cached is not None and cached > input_tokens:
        cached = None
        provenance.pop("cached_input_tokens", None)
    estimate = _estimated_usd(harbor.get("cost_usd"))
    if estimate is not None:
        provenance["cost_usd"] = "harbor.codex_pricing_estimate"
    return UsageTotals(
        input_tokens=input_tokens, cached_input_tokens=cached, output_tokens=tokens["output_tokens"],
        cost_usd=estimate, provenance=provenance or None,
    )
