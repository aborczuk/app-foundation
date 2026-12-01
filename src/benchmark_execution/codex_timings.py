"""Read timing intervals from retained rollouts using the pinned Langfuse parser."""

import os
import subprocess
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, Field, JsonValue, NonNegativeInt, ValidationError

from benchmark_execution.codex_events import iter_event_objects

_PINNED_BUNDLE = "48ba3ad550660ff3b9bdca075bf5f67f55e7263b573c40bfc38beddea248b57e"
_HOOK_ENTRY = b"\nrunHook().catch("
_TIMING_ENTRY = b"""
const intervals = [];
const capturedTurns = [];
for (const path of process.argv.slice(2)) {
    const { turns } = parseSession(await loadSession(path));
    for (const turn of turns) {
        capturedTurns.push({turn_id: turn.turnId, input: turn.userInput, output: turn.finalOutput});
        for (const step of turn.steps) {
            for (const call of step.toolCalls) {
                intervals.push({kind: "tool", name: toolObservationName(call), start_ms: call.startTime,
                    duration_ms: call.endTime >= call.startTime ? call.endTime - call.startTime : null,
                    input: call.args, output: call.output});
            }
        }
    }
}
process.stdout.write(JSON.stringify({intervals, turns: capturedTurns}));
"""
TIMING_FILE = "codex-timings.json"
BUNDLE_ENV = "LANGFUSE_CODEX_BUNDLE"


class ResponseTokens(BaseModel):
    """Retain Codex's per-response token counts without billing them again."""

    input_tokens: NonNegativeInt
    cached_input_tokens: NonNegativeInt
    output_tokens: NonNegativeInt


class CodexInterval(BaseModel):
    """Represent one rollout interval, including a missing completion timestamp."""

    kind: Literal["model", "tool"]
    name: str
    start_ms: NonNegativeInt
    duration_ms: NonNegativeInt | None
    tokens: ResponseTokens | None = None
    input: JsonValue = Field(default=None, exclude=True, repr=False)
    output: JsonValue = Field(default=None, exclude=True, repr=False)


class CodexTurn(BaseModel):
    """Carry the native parser's prompt and response in memory for private export."""

    turn_id: str
    input: JsonValue = Field(default=None, repr=False)
    output: JsonValue = Field(default=None, repr=False)


class CodexTimings(BaseModel):
    """Keep bounded timing data and a safe explanation when it is unavailable."""

    intervals: tuple[CodexInterval, ...] = ()
    gap: str | None = None
    turns: tuple[CodexTurn, ...] = Field(default=(), exclude=True, repr=False)


def _response_intervals(rollout: Path) -> list[CodexInterval]:
    """Measure the elapsed interval between the last known boundary and recorded usage."""
    intervals = []
    start = None
    model = "Unknown model"
    responses = set()
    for record in iter_event_objects(rollout):
        kind, payload = record.get("type"), record.get("payload")
        if not isinstance(payload, dict) or kind not in {"turn_context", "event_msg", "token_usage_record"}:
            continue
        timestamp = record.get("timestamp")
        if not isinstance(timestamp, str):
            continue
        try:
            parsed = datetime.fromisoformat(timestamp)
            if parsed.tzinfo is None:
                continue
            end = round(parsed.timestamp() * 1000)
        except (ValueError, OverflowError):
            continue
        if kind == "turn_context":
            start = end
            model = str(payload.get("model") or "Unknown model")
        elif kind == "event_msg" and payload.get("type") == "item_completed":
            item = payload.get("item")
            completed = payload.get("completed_at_ms")
            if (isinstance(item, dict) and item.get("type") in {"CustomToolCall", "McpToolCall"}
                    and isinstance(completed, int)):
                start = max(start or completed, completed)
        elif kind == "token_usage_record":
            response = payload.get("response_id")
            if isinstance(response, str) and response in responses:
                continue
            try:
                tokens = ResponseTokens.model_validate(payload.get("usage"))
            except ValidationError:
                continue
            if isinstance(response, str):
                responses.add(response)
            estimated_start = start if start is not None and 0 <= start <= end else end
            duration = end - estimated_start if estimated_start < end else None
            intervals.append(CodexInterval(kind="model", name=model, start_ms=estimated_start,
                                           duration_ms=duration, tokens=tokens))
            start = end
    return intervals


def _tool_intervals(rollouts: list[Path]) -> CodexTimings:
    """Run the pinned parser with no telemetry credentials and keep its observed tool intervals."""
    plugin = Path(os.environ.get(BUNDLE_ENV) or
                  "config/langfuse/.codex-marketplace/plugins/private-tracing/dist/index.mjs")
    try:
        bundle = plugin.read_bytes()
    except OSError:
        return CodexTimings(gap="The pinned Codex tracing plugin bundle is unavailable.")
    source, entry, _ = bundle.partition(_HOOK_ENTRY)
    if not entry or sha256(bundle).hexdigest() != _PINNED_BUNDLE:
        return CodexTimings(gap="The Codex tracing plugin bundle does not match the pin.")
    try:
        with NamedTemporaryFile(suffix=".mjs") as script:
            script.write(source + _TIMING_ENTRY)
            script.flush()
            process = subprocess.run(
                ["node", script.name, *map(str, rollouts)], capture_output=True, timeout=2,
                check=True, env={"PATH": os.environ.get("PATH", os.defpath)},
            )
        return CodexTimings.model_validate_json(process.stdout)
    except (OSError, subprocess.SubprocessError, ValidationError):
        return CodexTimings(gap="The pinned parser could not read the retained Codex rollouts.")


def collect_codex_timings(directory: Path) -> CodexTimings:
    """Join independent response and tool evidence from the same retained Harbor rollouts."""
    rollouts = sorted(directory.glob("harbor/trial/*/agent/sessions/**/rollout-*.jsonl"))
    if not rollouts:
        return CodexTimings(gap="Harbor retained no Codex rollout files.")
    tools = _tool_intervals(rollouts)
    responses = [interval for rollout in rollouts for interval in _response_intervals(rollout)]
    intervals = tuple(sorted((*tools.intervals, *responses), key=lambda interval: interval.start_ms))
    gap = tools.gap or (None if intervals else "The retained rollouts had no timing intervals.")
    return CodexTimings(intervals=intervals, gap=gap, turns=tools.turns)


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
