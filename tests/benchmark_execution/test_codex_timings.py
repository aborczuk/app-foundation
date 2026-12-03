"""Tests for extracting benchmark timings from retained Codex event records."""

import json
from datetime import datetime, timezone
from pathlib import Path

from benchmark_execution.codex_timings import collect_codex_timings


def test_collects_model_tokens_and_tool_duration_from_rollout_events(tmp_path: Path) -> None:
    """Read timing and usage from the same saved Codex JSONL used by the exporter."""
    rollout = tmp_path / "harbor" / "agent" / "rollout-1.jsonl"
    rollout.parent.mkdir(parents=True)
    start_ms = int(datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    events = [
        {
            "type": "turn_context",
            "timestamp": "2026-12-02T12:00:00+00:00",
            "payload": {"model": "gpt-6"},
        },
        {
            "type": "event_msg",
            "timestamp": "2026-12-02T12:00:03+00:00",
            "payload": {
                "type": "item_completed",
                "started_at_ms": start_ms + 1000,
                "completed_at_ms": start_ms + 3000,
                "item": {"type": "McpToolCall", "id": "tool-1", "tool": "semble.search"},
            },
        },
        {
            "type": "token_usage_record",
            "timestamp": "2026-12-02T12:00:05+00:00",
            "payload": {
                "response_id": "response-1",
                "usage": {"input_tokens": 100, "cached_input_tokens": 50, "output_tokens": 20},
            },
        },
    ]
    rollout.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")

    timings = collect_codex_timings(tmp_path)

    tool, model = timings.intervals
    assert (tool.kind, tool.name, tool.start_ms, tool.duration_ms) == (
        "tool", "semble.search", start_ms + 1000, 2000
    )
    assert (model.kind, model.name, model.duration_ms) == ("model", "gpt-6", 2000)
    assert model.tokens is not None
    assert (model.tokens.input_tokens, model.tokens.cached_input_tokens, model.tokens.output_tokens) == (100, 50, 20)
    assert timings.gap is None


def test_tool_duration_is_unknown_when_start_time_is_missing(tmp_path: Path) -> None:
    """Keep a completed call visible while marking unavailable duration as unknown."""
    rollout = tmp_path / "rollout-1.jsonl"
    rollout.write_text(json.dumps({
        "type": "event_msg",
        "timestamp": "2026-12-02T12:00:03+00:00",
        "payload": {
            "type": "item_completed",
            "completed_at_ms": 3000,
            "item": {"type": "CustomToolCall", "id": "tool-1", "name": "read_file"},
        },
    }) + "\n", encoding="utf-8")

    timings = collect_codex_timings(tmp_path)

    assert len(timings.intervals) == 1
    assert timings.intervals[0].kind == "tool"
    assert timings.intervals[0].duration_ms is None
