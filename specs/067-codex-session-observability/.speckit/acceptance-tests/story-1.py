"""Live acceptance checks for ordinary Codex sessions in private Langfuse."""

import asyncio
import base64
import json
import os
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


async def live_turn(cwd: Path, env: dict[str, str], command_prefix: list[str]) -> tuple[str, list[dict]]:
    """Read hook event entries over the Codex app-server protocol used by Desktop."""
    server = await asyncio.create_subprocess_exec(
        *command_prefix,
        "codex",
        "app-server",
        "--stdio",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        env=env,
    )
    assert server.stdin is not None and server.stdout is not None
    writer, reader = server.stdin, server.stdout

    async def send(message: dict) -> None:
        """Send one newline-delimited app-server message."""
        writer.write((json.dumps(message) + "\n").encode())
        await writer.drain()

    async def receive() -> dict:
        """Decode one response or notification, failing on a premature shutdown."""
        line = await reader.readline()
        assert line, "Codex app-server closed before the turn completed"
        return json.loads(line)

    try:
        async with asyncio.timeout(90):
            await send({"id": 0, "method": "initialize", "params": {
                "clientInfo": {"name": "observability-acceptance", "version": "1.0"},
                "capabilities": {"experimentalApi": True},
            }})
            assert "result" in await receive()
            await send({"method": "initialized"})
            await send({"id": 1, "method": "thread/start", "params": {
                "cwd": str(cwd), "sandbox": "read-only", "approvalPolicy": "never",
            }})
            while (response := await receive()).get("id") != 1:
                pass
            assert "result" in response, response
            session_id = response["result"]["thread"]["id"]
            await send({"id": 2, "method": "turn/start", "params": {
                "threadId": session_id,
                "input": [{"type": "text", "text": "Reply exactly with 067-ROUTING-OK."}],
            }})
            events = []
            while True:
                event = await receive()
                if event.get("id") == 2:
                    assert "result" in event, event
                if event.get("params", {}).get("threadId") != session_id:
                    continue
                events.append(event)
                if event.get("method") == "turn/completed":
                    assert event["params"]["turn"]["status"] == "completed"
                    return session_id, events
    finally:
        if server.returncode is None:
            server.kill()
        await server.wait()


@pytest.mark.parametrize(
    ("failure", "warning"),
    [
        ("conflict", "export skipped: missing or conflicting loopback configuration"),
        ("profile", "export skipped: missing private profile or unreadable configuration"),
        ("connection", "export incomplete; check local Langfuse at 127.0.0.1:3000"),
    ],
)
def test_export_failure_is_nonblocking(tmp_path: Path, failure: str, warning: str) -> None:
    """A live turn must warn and finish while the test process cannot export."""
    env = os.environ.copy()
    for name in ("LANGFUSE_CODEX_BASE_URL", "LANGFUSE_BASE_URL", "LANGFUSE_BASEURL"):
        env.pop(name, None)
    command_prefix = []
    if failure == "conflict":
        env["LANGFUSE_BASE_URL"] = "http://192.0.2.1:3000"
    else:
        # Limit the fault to the new app-server process and its hook. Keep the
        # shared configuration and local Langfuse service available to other chats.
        codex_home = Path(env.get("CODEX_HOME") or Path.home() / ".codex").resolve()
        profile = json.dumps(str(codex_home / "langfuse-private.json"))
        denial = (
            f"(deny file-read-data (literal {profile}))"
            if failure == "profile"
            else '(deny network-outbound (remote ip "localhost:3000"))'
        )
        command_prefix = ["/usr/bin/sandbox-exec", "-p", f"(version 1) (allow default) {denial}"]
    session_id, events = asyncio.run(live_turn(tmp_path, env, command_prefix))
    entries = [
        entry
        for event in events
        if event.get("method") == "hook/completed"
        and event["params"]["run"]["statusMessage"] == "Saving Codex trace to private Langfuse"
        for entry in event["params"]["run"]["entries"]
    ]
    assert {"kind": "warning", "text": f"[langfuse-private] {warning}"} in entries
    assert observations(session_id) == []
