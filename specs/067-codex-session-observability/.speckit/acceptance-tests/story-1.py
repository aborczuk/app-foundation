"""Live acceptance checks for ordinary Codex sessions in private Langfuse."""

import asyncio
import base64
import json
import os
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

ROOT = Path(__file__).resolve().parents[4]
SESSIONS = [
    pytest.param(
        "01a23201-32d0-72d0-8122-ec4d332a9ebe",
        {
            "01a23201-3796-7501-a6e1-c697073f7f8e": "85bbe252af754c941e3f54e49f5d2600",
            "01a23202-20b9-7670-ba5a-29bb7338ec3a": "8635b804e863b41eb391219f7f124f94",
        },
        "synthetic-067-cli",
        id="cli",
    ),
    pytest.param(
        "01a23211-affa-77d0-915c-e365809aa055",
        {
            "01a23211-b301-7d73-8aca-6ffcab20e05c": "52609b64c3733967bcea388c5e13fd5a",
            "01a23212-54f6-7b21-b589-cb2af9f932fd": "5ecb48dd8d11372dfcd53e0591a117ea",
        },
        "067-DESKTOP-SYNTHETIC",
        id="desktop",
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


def source_turns(session_id: str) -> dict[str, list[dict]]:
    """Load only the designated synthetic session and match its export receipt."""
    codex_home = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
    rollout, = (codex_home / "sessions").glob(f"*/*/*/rollout-*{session_id}.jsonl")
    turns = {}
    current = None
    for line in rollout.read_text().splitlines():
        row = json.loads(line)
        kind = row["payload"].get("type")
        if kind == "task_started":
            current = row["payload"]["turn_id"]
            turns[current] = []
        if current is not None:
            turns[current].append(row)
        if kind == "task_complete":
            assert row["payload"]["turn_id"] == current
            current = None
    assert rollout.with_suffix(".jsonl.langfuse").read_text().splitlines() == list(turns)
    return turns


def milliseconds(value: str) -> int:
    """Convert a source or API timestamp to integer milliseconds."""
    return round(datetime.fromisoformat(value).timestamp() * 1000)


def source_usage(payload: dict) -> tuple[int, ...]:
    """Express source token counts in Langfuse's five usage buckets."""
    usage = payload["info"]["last_token_usage"]
    return (
        usage["input_tokens"] - usage["cached_input_tokens"],
        usage["output_tokens"] - usage["reasoning_output_tokens"],
        usage["total_tokens"],
        usage["cached_input_tokens"],
        usage["reasoning_output_tokens"],
    )


def assert_model_fields(events: list[dict], models: list[dict], turn: dict) -> None:
    """Compare model identity, model I/O, usage, and emitted reasoning summaries."""
    context, = [event["payload"] for event in events if event["type"] == "turn_context"]
    assert models and {row["model"] for row in models} == {context["model"]}
    usage_fields = ("input", "output", "total", "input_cached_tokens", "output_reasoning_tokens")
    assert Counter(tuple(row["usageDetails"][field] for field in usage_fields) for row in models) == Counter(
        source_usage(event["payload"])
        for event in events
        if event["payload"].get("type") == "token_count" and event["payload"].get("info")
    )
    outputs = [json.loads(row["output"]) for row in models]
    assert any(output.get("content") == turn["output"] for output in outputs)
    summaries = [part for event in events if event["payload"].get("type") == "reasoning"
                 for part in event["payload"].get("summary", [])]
    assert [json.loads(output["reasoning"]) for output in outputs if output.get("reasoning")] == summaries
    for row in models:
        messages = json.loads(row["input"])
        assert messages
        if turn["input"] is not None:
            assert {"role": "user", "content": turn["input"]} in messages


def assert_tool_fields(events: list[dict], rows: list[dict]) -> None:
    """Match shell dispatch payloads and native MCP payloads and timestamps."""
    shell_calls = [event for event in events if event["payload"].get("type") == "custom_tool_call"
                   and event["payload"]["name"] == "exec"]
    tool_outputs = {event["payload"]["call_id"]: event for event in events
                    if event["payload"].get("type") == "custom_tool_call_output"}
    shell_rows = [row for row in rows if row["name"] == "exec"]
    assert len(shell_rows) == len(shell_calls)
    for call in shell_calls:
        source = call["payload"]
        response = tool_outputs[source["call_id"]]
        stored, = [row for row in shell_rows if row["input"] == source["input"]]
        assert json.loads(stored["output"]) == response["payload"]["output"]
        assert milliseconds(stored["startTime"]) == milliseconds(call["timestamp"])
        assert milliseconds(stored["endTime"]) == milliseconds(response["timestamp"])
    for event in events:
        payload = event["payload"]
        if payload.get("type") != "item_completed" or payload["item"]["type"] != "McpToolCall":
            continue
        item = payload["item"]
        stored, = [row for row in rows if row["name"] == f"{item['server']}.{item['tool']}"
                   and milliseconds(row["startTime"]) == payload["started_at_ms"]]
        assert json.loads(stored["input"]) == item["arguments"]
        assert json.loads(stored["output"]) == item["result"]
        assert milliseconds(stored["endTime"]) == payload["completed_at_ms"]
        assert item["status"] == "completed" and stored["level"] == "DEFAULT"


@pytest.mark.parametrize(("session_id", "trace_ids", "shell_marker"), SESSIONS)
def test_synthetic_session_matches_source(session_id: str, trace_ids: dict[str, str], shell_marker: str) -> None:
    """Both clients preserve exactly the initial and resumed synthetic turns."""
    turns = source_turns(session_id)
    rows = observations(session_id)
    roots = [row for row in rows if row["name"] == "Codex Turn"]
    assert list(turns) == list(trace_ids)
    assert len(roots) == 2 and {row["traceId"] for row in roots} == set(trace_ids.values())
    assert {row["traceId"] for row in rows} == set(trace_ids.values())
    assert len({row["id"] for row in rows}) == len(rows)
    assert any(row["name"] == "exec" and shell_marker in row["output"] for row in rows)
    assert any(row["name"] == "semble.search" for row in rows)
    for turn_id, trace_id in trace_ids.items():
        events = turns[turn_id]
        trace = [row for row in rows if row["traceId"] == trace_id]
        root, = [row for row in roots if row["traceId"] == trace_id]
        assert root["output"] == events[-1]["payload"]["last_agent_message"]
        prompts = [part["text"] for event in events if event["payload"].get("type") == "item_completed"
                   and event["payload"]["item"]["type"] == "UserMessage"
                   for part in event["payload"]["item"]["content"] if part["type"] == "text"]
        assert root["input"] == ("\n".join(prompts) if prompts else None)
        for row in trace:
            assert milliseconds(row["startTime"]) <= milliseconds(row["endTime"])
        assert_model_fields(events, [row for row in trace if row["name"] == "LLM"], root)
        assert_tool_fields(events, trace)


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
