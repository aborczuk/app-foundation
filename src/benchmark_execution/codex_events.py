"""Read the pinned Codex agent's exec JSON stream from a task artifact."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_MAX_EVENT_BYTES = 1024 * 1024
CODEX_EVENT_SOURCE = "codex.exec_json"


def iter_codex_events(artifact: Path) -> Iterator[dict[str, Any]]:
    """Yield bounded JSON objects, skipping log text, oversized and malformed records."""
    try:
        with artifact.open("rb") as stream:
            while line := stream.readline(_MAX_EVENT_BYTES + 1):
                if len(line) > _MAX_EVENT_BYTES:
                    while line and not line.endswith(b"\n"):
                        line = stream.readline(_MAX_EVENT_BYTES + 1)
                    continue
                try:
                    event = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(event, dict):
                    yield event
    except OSError:
        return
