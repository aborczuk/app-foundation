"""Read timing intervals and token counts from retained Codex rollouts."""

import json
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
    input: str | None = None
    output: str | None = None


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


def _payload_text(value: object) -> str | None:
    """Preserve a recorded tool payload as readable text for the comparison report."""
    if value is None:
        return None
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)


def _response_intervals(rollout: Path) -> list[CodexInterval]:
    """Measure model response intervals from Codex usage and boundary events."""
    intervals = []
    start = None
    model = "Unknown model"
    responses = set()
    for record in iter_event_objects(rollout):
        kind, payload = record.get("type"), record.get("payload")
        if not isinstance(payload, dict) or kind not in {"turn_context", "event_msg", "token_usage_record"}:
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


def _outer_tool_intervals(rollout: Path) -> list[CodexInterval]:
    """Pair model-visible Codex tool calls with their recorded outputs."""
    calls = {}
    outputs = {}
    for record in iter_event_objects(rollout):
        if record.get("type") != "response_item":
            continue
        payload = record.get("payload")
        if not isinstance(payload, dict):
            continue
        call_id = payload.get("call_id")
        if not isinstance(call_id, str):
            continue
        if payload.get("type") == "custom_tool_call":
            calls[call_id] = (record, payload)
        elif payload.get("type") == "custom_tool_call_output":
            outputs[call_id] = (record, payload)

    intervals = []
    for call_id, (start_record, call) in calls.items():
        start = _event_timestamp_ms(start_record)
        if start is None or start < 0:
            continue
        output_record, output = outputs.get(call_id, (None, {}))
        end = _event_timestamp_ms(output_record) if output_record else None
        duration = end - start if end is not None and end >= start else None
        intervals.append(CodexInterval(
            kind="tool", name=str(call.get("name") or "Custom tool"), start_ms=start,
            duration_ms=duration, input=_payload_text(call.get("input")),
            output=_payload_text(output.get("output")),
        ))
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
        item_type = item["type"]
        name = item.get("tool") or item.get("name")
        if not name:
            name = "Shell" if item_type == "CommandExecution" else item_type
        if item_type == "CommandExecution":
            call_input = _payload_text({key: item[key] for key in ("command", "cwd", "parsed_cmd") if key in item})
            call_output = _payload_text({key: item[key] for key in ("aggregated_output", "exit_code", "status") if key in item})
        else:
            call_input = _payload_text({key: item[key] for key in ("server", "tool", "arguments", "input") if key in item})
            call_output = _payload_text({key: item[key] for key in ("result", "output", "status") if key in item})
        intervals.append(CodexInterval(kind="tool", name=str(name), start_ms=started,
                                       duration_ms=duration, input=call_input, output=call_output))
    return intervals


def collect_codex_timings(directory: Path) -> CodexTimings:
    """Collect local timing evidence from retained Codex rollout event records."""
    rollouts = find_codex_rollouts(directory)
    if not rollouts:
        return CodexTimings(gap="Harbor retained no Codex rollout files.")
    intervals = [interval for rollout in rollouts
                 for interval in (*_response_intervals(rollout), *_outer_tool_intervals(rollout),
                                  *_tool_intervals(rollout))]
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
