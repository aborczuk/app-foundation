"""Check redacted tool attribution from the Codex exec JSON event shape."""

import json
from pathlib import Path

from benchmark_execution.models import TaskRunIdentity
from benchmark_execution.tool_events import collect_tool_events


def test_tool_events_join_one_trace_and_count_each_completed_item_once(tmp_path: Path) -> None:
    """Attribute native MCP and read-code events without persisting command or tool content."""
    identity = TaskRunIdentity(run_id="run", task_id="task", configuration_id="foundation", trace_id="a" * 32)
    items = [
        {"type": "mcp_tool_call", "id": "item_1", "server": "semble", "tool": "search", "status": "completed"},
        {"type": "mcp_tool_call", "id": "item_2", "server": "codegraph", "tool": "find_code", "status": "failed"},
        {"type": "mcp_tool_call", "id": "item_3", "server": "codebase-lsp", "tool": "get_type", "status": "completed"},
        {"type": "command_execution", "id": "item_4", "status": "completed",
         "command": "/bin/bash -lc 'uv run --no-sync python scripts/read_code.py window private.py 1 4'"},
        {"type": "command_execution", "id": "item_5", "status": "failed",
         "command": "uv run python scripts/read_code.py find name needle && false"},
    ]
    artifact = tmp_path / "codex.txt"
    with artifact.open("w", encoding="utf-8") as out:
        out.write("installer log\n{broken\n")
        for item in items:
            item = {**item, "arguments": {"query": "fixture-secret"}, "aggregated_output": "fixture-secret"}
            for stage in ("item.started", "item.completed", "item.completed"):
                out.write(json.dumps({"type": stage, "item": item}) + "\n")
        out.write(json.dumps({"type": "item.started", "item": {**items[0], "id": "item_6"}}) + "\n")

    events = collect_tool_events(artifact, identity)
    assert [(event.component, event.name, event.status) for event in events] == [
        ("semble", "search", "completed"),
        ("codegraph", "find_code", "failed"),
        ("codebase-lsp", "get_type", "completed"),
        ("read-code", "window", "completed"),
        ("shell", "command_execution", "failed"),
    ]
    assert all(event.kind == "tool" and event.trace_id == identity.trace_id for event in events)
    assert all(event.source == "codex.exec_json" for event in events)
    serialized = "".join(event.model_dump_json() for event in events)
    assert "fixture-secret" not in serialized and "private.py" not in serialized and "needle" not in serialized
