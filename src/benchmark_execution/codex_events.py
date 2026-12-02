"""Read bounded JSON Lines records from benchmark task artifacts."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_MAX_EVENT_BYTES = 1024 * 1024
CODEX_EVENT_SOURCE = "codex.exec_json"


def iter_event_objects(artifact: Path) -> Iterator[dict[str, Any]]:
    """Yield bounded JSON objects, skipping log text, oversized and malformed records."""
    for _, event in iter_numbered_event_objects(artifact):
        yield event


def iter_numbered_event_objects(artifact: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """Read events with their original line numbers for links to local evidence."""
    try:
        with artifact.open("rb") as stream:
            number = 0
            while line := stream.readline(_MAX_EVENT_BYTES + 1):
                number += 1
                if len(line) > _MAX_EVENT_BYTES:
                    while line and not line.endswith(b"\n"):
                        line = stream.readline(_MAX_EVENT_BYTES + 1)
                    continue
                try:
                    event = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(event, dict):
                    yield number, event
    except OSError:
        return
