"""Verify source precedence and partial coverage for Codex benchmark usage."""

import json
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

from benchmark_execution.usage import collect_usage


def _write_events(path: Path, *events: Mapping[str, object]) -> None:
    """Write the event shapes from the pinned agent's exec JSON transcript."""
    path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")


def test_usage_prefers_harbor_totals_without_adding_overlapping_events(tmp_path: Path) -> None:
    """Fill missing counters from complete Codex turns without counting duplicate terminals or tools."""
    artifact = tmp_path / "codex.txt"
    start = {"type": "turn.started"}
    first = {"type": "turn.completed", "usage": {"input_tokens": 10, "cached_input_tokens": 3, "output_tokens": 2}}
    second = {"type": "turn.completed", "usage": {"input_tokens": 20, "cached_input_tokens": 0, "output_tokens": 5}}
    tool = {"type": "item.completed", "item": {"type": "mcp_tool_call", "usage": {"output_tokens": 1000}}}
    _write_events(artifact, start, tool, first, first, start, second)

    usage = collect_usage(artifact, {"n_input_tokens": 31, "n_cache_tokens": None, "cost_usd": "0.000101"})

    assert (usage.input_tokens, usage.cached_input_tokens, usage.output_tokens, usage.cost_usd) == (
        31, 3, 7, Decimal("0.000101"),
    )
    assert usage.provenance == {
        "input_tokens": "harbor.agent_result",
        "cached_input_tokens": "codex.exec_json",
        "output_tokens": "codex.exec_json",
        "cost_usd": "harbor.codex_pricing_estimate",
    }


def test_usage_preserves_zero_and_omits_partial_or_invalid_counters(tmp_path: Path) -> None:
    """Do not present a partial Codex transcript or invalid pricing as whole-run usage."""
    artifact = tmp_path / "codex.txt"
    _write_events(
        artifact, {"type": "turn.started"},
        {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 2}},
        {"type": "turn.started"}, {"type": "turn.failed"},
    )

    usage = collect_usage(artifact, {"n_input_tokens": 0, "n_cache_tokens": 1, "n_output_tokens": True, "cost_usd": "NaN"})

    assert usage.input_tokens == 0
    assert usage.output_tokens is None and usage.cached_input_tokens is None and usage.cost_usd is None
    assert usage.provenance == {"input_tokens": "harbor.agent_result"}
    assert collect_usage(tmp_path / "missing.txt", None).provenance is None
