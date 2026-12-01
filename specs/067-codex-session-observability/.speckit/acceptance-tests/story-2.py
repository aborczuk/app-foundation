"""Verify the saved private Langfuse dashboard and workflow drill-down."""

import json
from pathlib import Path
from runpy import run_path
from urllib.parse import urlencode

_dashboard = run_path(str(Path(__file__).resolve().parents[4] / "config/langfuse/dashboard.py"))
DASHBOARDS = _dashboard["DASHBOARDS"]
DEFINITION = _dashboard["DEFINITION"]
LocalLangfuse = _dashboard["LocalLangfuse"]


def test_saved_dashboard_matches_definition() -> None:
    """Require the saved layout and Langfuse widgets in the private project."""
    client = LocalLangfuse()
    definition = json.loads(DEFINITION.read_text())
    matches = [item for item in client.list_dashboards() if item["name"] == definition["name"]]
    assert len(matches) == 1, "Provision the versioned dashboard before running acceptance"
    saved = client.request(f"{DASHBOARDS}/{matches[0]['id']}")
    assert {key: saved[key] for key in definition} == definition


def test_ordinary_session_history_and_source_filter() -> None:
    """Retrieve previously captured and newer ordinary Codex trace data by source."""
    client = LocalLangfuse()
    sessions = {
        "01a23201-32d0-72d0-8122-ec4d332a9ebe": "85bbe252af754c941e3f54e49f5d2600",
        "01a23247-b50c-7443-ac42-afbd0cecca5d": "99f91a7f69e92ac8c55210ea27721a27",
    }
    first_times = []
    for session_id, trace_id in sessions.items():
        filters = [{"type": "string", "column": "sessionId", "operator": "=", "value": session_id}]
        query = urlencode({"filter": json.dumps(filters), "fields": "core,basic,time,usage", "limit": 100})
        rows = client.request(f"/api/public/v2/observations?{query}")["data"]
        trace = [row for row in rows if row["traceId"] == trace_id]
        assert trace and all(row["sessionId"] == session_id for row in rows)
        first_times.append(min(row["startTime"] for row in trace))
        environment = trace[0]["environment"]
        filters.append({"type": "stringOptions", "column": "environment", "operator": "any of", "value": [environment]})
        filtered_query = urlencode({"filter": json.dumps(filters), "fields": "core,basic", "limit": 100})
        filtered = client.request(f"/api/public/v2/observations?{filtered_query}")["data"]
        assert {row["id"] for row in trace} <= {row["id"] for row in filtered}
        filters[-1]["value"] = ["harbor-benchmark"]
        other_query = urlencode({"filter": json.dumps(filters), "fields": "core,basic", "limit": 100})
        assert not client.request(f"/api/public/v2/observations?{other_query}")["data"]
    assert first_times[0] < first_times[1]


def test_failed_speckit_step_is_in_trace() -> None:
    """Find the real tasking completion result in its saved tool output."""
    trace_id = "4c95ed9252f92cf1470d575954a24341"
    run_id = "run_20261201T185559Z_067:tasking"
    query = urlencode({"traceId": trace_id, "fields": "core,basic,time,io", "limit": 100})
    rows = LocalLangfuse().request(f"/api/public/v2/observations?{query}")["data"]
    pending = [row.get("output") for row in rows]
    results = []
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            if item.get("correlation_id") == run_id:
                results.append(item)
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, str):
            for line in item.splitlines():
                try:
                    pending.append(json.loads(line))
                except (ValueError, RecursionError):
                    continue
    assert any(
        result.get("phase") == "tasking"
        and result.get("operation") == "completion"
        and result.get("duration_ms", -1) >= 0
        and result.get("exit_code") == 1
        and "artifact_not_created" in result.get("reasons", [])
        for result in results
    ), "The failed tasking step was not found in the saved trace"
