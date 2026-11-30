"""Exercise the pinned native CodeGraph server over its MCP transport."""

import asyncio
import os
import subprocess
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

from scripts import read_code

CODEGRAPH = Path(__file__).resolve().parents[2] / "node_modules/.bin/codegraph"
SOURCE = """\
def old_target():
    return 'old'


def new_target():
    return 'new'


def controller():
    return old_target()
"""
MCP_TOOLS = {"search", "callers", "callees", "impact", "status"}


@pytest.fixture
def codegraph_project(tmp_path: Path) -> tuple[Path, StdioServerParameters]:
    """Create and index an isolated repository using the npm-pinned executable."""
    if not CODEGRAPH.is_file():
        pytest.skip("Run npm ci to install the pinned native CodeGraph executable")
    source = tmp_path / "app.py"
    source.write_text(SOURCE, encoding="utf-8")
    env = {
        **os.environ,
        "CODEGRAPH_MCP_TOOLS": ",".join(sorted(MCP_TOOLS)),
        "CODEGRAPH_NO_DAEMON": "1",
        "CODEGRAPH_TELEMETRY": "0",
        "CODEGRAPH_WATCH_DEBOUNCE_MS": "4000",
    }
    completed = subprocess.run(
        [str(CODEGRAPH), "init", "--yes", "--local-only", str(tmp_path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=40,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return source, StdioServerParameters(
        command=str(CODEGRAPH),
        args=["serve", "--mcp", "--no-telemetry", "--path", str(tmp_path)],
        cwd=tmp_path,
        env=env,
    )


async def call_text(session: ClientSession, name: str, **arguments: str) -> str:
    """Read the native MCP tool response and fail on a protocol-level tool error."""
    result = await session.call_tool(f"codegraph_{name}", arguments)
    text = "\n".join(item.text for item in result.content if isinstance(item, TextContent))
    assert not result.isError and text, text
    return text


async def check_watcher(source: Path, server: StdioServerParameters) -> None:
    """Observe the pending notice and subsequent graph update in one session."""
    async with asyncio.timeout(30), stdio_client(server) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            available = {tool.name for tool in (await session.list_tools()).tools}
            assert {f"codegraph_{name}" for name in MCP_TOOLS} <= available
            assert "controller" in await call_text(session, "search", query="controller")
            assert "controller" in await call_text(session, "callers", symbol="old_target")
            assert "controller" in await call_text(session, "impact", symbol="old_target")
            assert "app.py" in await call_text(session, "callees", symbol="controller")
            assert "old_target" in await call_text(session, "callees", symbol="controller")
            assert await call_text(session, "status")

            source.write_text(SOURCE.replace("return old_target()", "return new_target()"), encoding="utf-8")
            pending = ""
            for _ in range(20):
                pending = await call_text(session, "callees", symbol="controller")
                if "pending sync" in pending and "app.py" in pending:
                    break
                await asyncio.sleep(0.1)
            else:
                pytest.fail(f"Native MCP did not report an edit pending sync: {pending}")

            current = ""
            for _ in range(60):
                current = await call_text(session, "callees", symbol="controller")
                if "new_target" in current and "old_target" not in current and "pending sync" not in current:
                    break
                await asyncio.sleep(0.2)
            else:
                pytest.fail(f"Native MCP did not replace the previous relationship: {current}")


def test_native_mcp_reports_pending_paths_and_updates_the_graph(
    codegraph_project: tuple[Path, StdioServerParameters],
) -> None:
    """Verify active watcher freshness without an explicit refresh."""
    asyncio.run(check_watcher(*codegraph_project))


async def check_disconnected_edit(source: Path, server: StdioServerParameters) -> None:
    """Edit after the embedded MCP process exits, then issue one structural query."""
    async with asyncio.timeout(30):
        async with stdio_client(server) as (reader, writer), ClientSession(reader, writer) as session:
            await session.initialize()
            before = await call_text(session, "callees", symbol="controller")
            assert "old_target" in before and "new_target" not in before, before

        source.write_text(SOURCE.replace("return old_target()", "return new_target()"), encoding="utf-8")

        async with stdio_client(server) as (reader, writer), ClientSession(reader, writer) as session:
            await session.initialize()
            first_reply = await call_text(session, "callees", symbol="controller")
            assert "new_target" in first_reply and "old_target" not in first_reply, first_reply
            old_callers = await call_text(session, "callers", symbol="old_target")
            assert "controller" not in old_callers, old_callers


def test_native_mcp_reconciles_disconnected_edits_on_first_query(
    codegraph_project: tuple[Path, StdioServerParameters],
) -> None:
    """Verify that the first native structural query reflects an offline edit."""
    asyncio.run(check_disconnected_edit(*codegraph_project))


def test_read_code_routes_structural_queries_to_native_mcp(
    codegraph_project: tuple[Path, StdioServerParameters],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify structural CLI answers, locations and version using the actual server."""
    source, _ = codegraph_project
    monkeypatch.setattr(read_code, "REPO_ROOT", source.parent)
    monkeypatch.setenv("CODEGRAPH_NO_DAEMON", "1")
    assert read_code.main(["find", "name", "controller"]) == 0
    assert f"location: {source}:9" in capsys.readouterr().out
    assert read_code.main(["analyze", "callers", "old_target", "--file", "app.py"]) == 0
    assert "caller_function: controller" in capsys.readouterr().out
    assert read_code.main(["analyze", "status"]) == 0
    assert "Running CodeGraph:** v1.6.6" in capsys.readouterr().out
