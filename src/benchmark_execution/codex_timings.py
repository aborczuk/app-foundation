"""Read timing intervals and token counts from retained Codex rollouts."""

from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, NonNegativeInt, ValidationError

from benchmark_execution.codex_artifacts import find_codex_rollouts
from benchmark_execution.codex_events import iter_event_objects

TIMING_FILE = "codex-timings.json"
_TOOL_ITEM_TYPES = {"CommandExecution", "CustomToolCall", "McpToolCall"}


class ResponseTokens(BaseModel):
    """Retain Codex's per-response token counts without billing them again."""

    input_tokens: NonNegativeInt
    cached_input_tokens: NonNegativeInt
    output_tokens: NonNegativeInt


class CodexInterval(BaseModel):
    """Represent one model or tool interval, including missing timestamps."""

    kind: Literal["model", "tool"]
    name: str
    start_ms: NonNegativeInt
    duration_ms: NonNegativeInt | None
    tokens: ResponseTokens | None = None
    interval_id: str | None = None
    parent_id: str | None = None
    layer: Literal["outer", "nested"] | None = None


class CodexTimings(BaseModel):
    """Keep bounded timing data and a safe explanation when it is unavailable."""

    intervals: tuple[CodexInterval, ...] = ()
    gap: str | None = None


def _event_timestamp_ms(record: dict) -> int | None:
    """Convert a timezone-aware rollout timestamp into milliseconds."""
    timestamp = record.get("timestamp")
    if not isinstance(timestamp, str):
        return None
    try:
        parsed = datetime.fromisoformat(timestamp)
        return round(parsed.timestamp() * 1000) if parsed.tzinfo is not None else None
    except (ValueError, OverflowError):
        return None


def _response_intervals(rollout: Path) -> list[CodexInterval]:
    """Measure model response intervals from Codex usage and boundary events."""
    intervals = []
    start = None
    model = "Unknown model"
    responses = set()
    for record in iter_event_objects(rollout):
        kind, payload = record.get("type"), record.get("payload")
        if not isinstance(payload, dict) or kind not in {
            "turn_context", "event_msg", "response_item", "token_usage_record"
        }:
            continue
        end = _event_timestamp_ms(record)
        if kind == "turn_context":
            if end is not None:
                start = end
            model = str(payload.get("model") or "Unknown model")
        elif kind == "event_msg" and payload.get("type") == "item_completed":
            item = payload.get("item")
            completed = payload.get("completed_at_ms")
            if (isinstance(item, dict) and item.get("type") in _TOOL_ITEM_TYPES
                    and isinstance(completed, int) and not isinstance(completed, bool)):
                start = max(start or completed, completed)
        elif (kind == "response_item" and payload.get("type") == "custom_tool_call_output"
              and end is not None):
            start = max(start or end, end)
        elif kind == "token_usage_record":
            response = payload.get("response_id")
            if isinstance(response, str) and response in responses:
                continue
            try:
                tokens = ResponseTokens.model_validate(payload.get("usage"))
            except ValidationError:
                continue
            if end is None:
                continue
            if isinstance(response, str):
                responses.add(response)
            estimated_start = start if start is not None and 0 <= start <= end else end
            duration = end - estimated_start if estimated_start < end else None
            intervals.append(CodexInterval(kind="model", name=model, start_ms=estimated_start,
                                           duration_ms=duration, tokens=tokens))
            start = end
    return intervals


def _tool_intervals(rollout: Path) -> list[CodexInterval]:
    """Read completed tool-call intervals directly from one rollout."""
    intervals = []
    seen = set()
    for record in iter_event_objects(rollout):
        payload = record.get("payload")
        if not isinstance(payload, dict) or payload.get("type") != "item_completed":
            continue
        item = payload.get("item")
        if not isinstance(item, dict) or item.get("type") not in _TOOL_ITEM_TYPES:
            continue
        item_id = item.get("id")
        if isinstance(item_id, str):
            if item_id in seen:
                continue
            seen.add(item_id)
        completed = payload.get("completed_at_ms")
        if not isinstance(completed, int) or isinstance(completed, bool):
            completed = _event_timestamp_ms(record)
        if completed is None or completed < 0:
            continue
        started = payload.get("started_at_ms")
        if not isinstance(started, int) or isinstance(started, bool) or started < 0 or started > completed:
            started = completed
            duration = None
        else:
            duration = completed - started
        name = item.get("tool") or item.get("name")
        if not name:
            name = "Shell" if item["type"] == "CommandExecution" else item["type"]
        intervals.append(CodexInterval(kind="tool", name=str(name), start_ms=started,
                                       duration_ms=duration,
                                       interval_id=f"{rollout.name}:item:{item_id}" if item_id else None,
                                       layer="nested"))
    return intervals


def _outer_tool_intervals(rollout: Path) -> list[CodexInterval]:
    """Pair model-visible custom tool calls with their recorded outputs."""
    starts: dict[str, tuple[int, str]] = {}
    intervals = []
    for record in iter_event_objects(rollout):
        payload = record.get("payload")
        if record.get("type") != "response_item" or not isinstance(payload, dict):
            continue
        item_type = payload.get("type")
        call_id = payload.get("call_id")
        if not isinstance(call_id, str):
            continue
        timestamp = _event_timestamp_ms(record)
        if timestamp is None or timestamp < 0:
            continue
        if item_type == "custom_tool_call":
            starts[call_id] = (timestamp, str(payload.get("name") or "Custom tool"))
        elif item_type == "custom_tool_call_output" and call_id in starts:
            started, name = starts.pop(call_id)
            if timestamp < started:
                continue
            intervals.append(CodexInterval(
                kind="tool", name=name, start_ms=started, duration_ms=timestamp - started,
                interval_id=f"{rollout.name}:call:{call_id}", layer="outer",
            ))
    return intervals


def _nest_tool_intervals(outer: list[CodexInterval], nested: list[CodexInterval]) -> list[CodexInterval]:
    """Link nested tool intervals to the smallest containing outer call."""
    linked = []
    for item in nested:
        if item.duration_ms is None:
            linked.append(item)
            continue
        end = item.start_ms + item.duration_ms
        parents = [parent for parent in outer
                   if parent.duration_ms is not None and parent.start_ms <= item.start_ms
                   and end <= parent.start_ms + parent.duration_ms]
        parent = min(parents, key=lambda candidate: candidate.duration_ms or 0) if parents else None
        linked.append(item.model_copy(update={"parent_id": parent.interval_id}) if parent else item)
    return [*outer, *linked]


def collect_codex_timings(directory: Path) -> CodexTimings:
    """Collect local timing evidence from retained Codex rollout event records."""
    rollouts = find_codex_rollouts(directory)
    if not rollouts:
        return CodexTimings(gap="Harbor retained no Codex rollout files.")
    intervals = []
    for rollout in rollouts:
        outer = _outer_tool_intervals(rollout)
        nested = _tool_intervals(rollout)
        intervals.extend((*_response_intervals(rollout), *_nest_tool_intervals(outer, nested)))
    intervals.sort(key=lambda interval: interval.start_ms)
    return CodexTimings(intervals=tuple(intervals),
                        gap=None if intervals else "The retained rollouts had no timing intervals.")


def save_codex_timings(directory: Path, timings: CodexTimings) -> None:
    """Atomically replace the timing evidence for this saved benchmark result."""
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as handle:
        temporary_path = Path(handle.name)
        try:
            handle.write(timings.model_dump_json(indent=2) + "\n")
            handle.flush()
            temporary_path.replace(directory / TIMING_FILE)
        finally:
            temporary_path.unlink(missing_ok=True)
