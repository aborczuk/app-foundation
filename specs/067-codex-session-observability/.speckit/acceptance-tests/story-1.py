"""Live acceptance checks for ordinary Codex sessions in private Langfuse."""

import base64
import json
import os
import subprocess
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

ROOT = Path(__file__).resolve().parents[4]
SESSIONS = [
    (
        "01a23201-32d0-72d0-8122-ec4d332a9ebe",
        {"85bbe252af754c941e3f54e49f5d2600", "8635b804e863b41eb391219f7f124f94"},
    ),
    (
        "01a23211-affa-77d0-915c-e365809aa055",
        {"52609b64c3733967bcea388c5e13fd5a", "5ecb48dd8d11372dfcd53e0591a117ea"},
    ),
]


def observations(session_id: str) -> list[dict]:
    """Fetch the synthetic session from the local project without exposing credentials."""
    values = dict(
        line.split("=", 1)
        for line in (ROOT / "config/langfuse/.env.local").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    key = values["LANGFUSE_INIT_PROJECT_PUBLIC_KEY"] + ":" + values["LANGFUSE_INIT_PROJECT_SECRET_KEY"]
    token = base64.b64encode(key.encode()).decode()
    filters = [{"type": "string", "column": "sessionId", "operator": "=", "value": session_id}]
    params = urlencode({"filter": json.dumps(filters), "fields": "core,basic,time,io,model,usage", "limit": 100})
    request = Request(
        "http://127.0.0.1:3000/api/public/v2/observations?" + params,
        headers={"Authorization": "Basic " + token, "x-langfuse-ingestion-version": "4"},
    )
    with urlopen(request, timeout=15) as response:
        data = json.load(response)
    assert len(data["data"]) < 100, "Fetch all pages before asserting counts"
    return data["data"]


@pytest.mark.parametrize(("session_id", "trace_ids"), SESSIONS)
def test_synthetic_sessions_have_two_distinct_turns(session_id: str, trace_ids: set[str]) -> None:
    """Both clients retain their two turns, model calls, shell calls and MCP details."""
    rows = observations(session_id)
    turns = [row for row in rows if row["name"] == "Codex Turn"]
    assert len(turns) == 2
    assert {row["traceId"] for row in turns} == trace_ids
    for trace_id in trace_ids:
        trace_rows = [row for row in rows if row["traceId"] == trace_id]
        assert any(row["name"] == "LLM" and row.get("modelId") for row in trace_rows)
        assert any(row.get("input") for row in trace_rows)
        assert any(row.get("output") for row in trace_rows)
        assert all(row.get("startTime") and row.get("endTime") for row in trace_rows)
    assert any(row["name"] == "exec" and row.get("input") and row.get("output") for row in rows)
    assert any(row["name"] == "semble.search" and row.get("input") and row.get("output") for row in rows)


def test_remaining_live_acceptance() -> None:
    """Keep the story red until field coverage and failure routing are verified."""
    pytest.fail("T004 still requires full field coverage and live failure-routing checks")


@pytest.mark.parametrize(("session_id", "trace_ids"), SESSIONS)
def test_model_usage_recorded(session_id: str, trace_ids: set[str]) -> None:
    """Each synthetic trace exposes model token usage from its LLM observations."""
    rows = observations(session_id)
    for trace_id in trace_ids:
        assert any(
            row["traceId"] == trace_id and row["name"] == "LLM" and row.get("usageDetails")
            for row in rows
        )


def test_conflicting_destination_is_nonblocking() -> None:
    """A real CLI turn must refuse a conflicting destination without blocking."""
    env = os.environ.copy()
    env["LANGFUSE_BASE_URL"] = "http://192.0.2.1:3000"
    result = subprocess.run(
        ["codex", "exec", "--json", "-s", "read-only", "--skip-git-repo-check",
         "For an isolated synthetic observability test, reply exactly with 067-ROUTING-OK."],
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0
    events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    session_id = next(event["thread_id"] for event in events if event.get("thread_id"))
    assert "067-ROUTING-OK" in result.stdout
    assert "missing or conflicting loopback configuration" in result.stderr + result.stdout
    assert observations(session_id) == []
