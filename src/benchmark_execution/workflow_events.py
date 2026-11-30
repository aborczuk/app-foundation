"""Record timing and outcomes from benchmark subprocesses in a task-local artifact."""

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

WORKFLOW_LOG_ENV = "BENCHMARK_WORKFLOW_LOG"
WORKFLOW_LOG_NAME = "benchmark-workflow.jsonl"
_TRACEPARENT = re.compile(r"00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}")
Attribute = str | int | bool


@dataclass(frozen=True)
class WorkflowEvent:
    """Capture a measured operation relative to the task's propagated W3C parent."""

    path: Path
    name: str
    traceparent: str
    started_at_unix_ns: int
    started_at_monotonic_ns: int
    attributes: dict[str, Attribute]

    def finish(self, **attributes: Attribute) -> None:
        """Append a complete measurement in one write without affecting the sampled operation."""
        record = {
            "name": self.name,
            "traceparent": self.traceparent,
            "started_at_unix_ns": self.started_at_unix_ns,
            "duration_ns": time.monotonic_ns() - self.started_at_monotonic_ns,
            "attributes": self.attributes | attributes,
        }
        line = (json.dumps(record, separators=(",", ":")) + "\n").encode()
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            try:
                os.write(fd, line)
            finally:
                os.close(fd)
        except OSError:
            return


def workflow_trace_id(traceparent: object) -> str | None:
    """Extract the validated trace ID from a recorded W3C parent."""
    parent = _TRACEPARENT.fullmatch(traceparent) if isinstance(traceparent, str) else None
    if parent is None or not all(int(value, 16) for value in parent.groups()):
        return None
    return parent[1]


def begin_workflow_event(name: str, **attributes: Attribute) -> WorkflowEvent | None:
    """Start timing when a task log and a valid propagated parent are configured."""
    path = Path(os.environ.get(WORKFLOW_LOG_ENV, ""))
    traceparent = os.environ.get("TRACEPARENT", "")
    if not path.is_absolute() or workflow_trace_id(traceparent) is None:
        return None
    return WorkflowEvent(path, name, traceparent, time.time_ns(), time.monotonic_ns(), attributes)
