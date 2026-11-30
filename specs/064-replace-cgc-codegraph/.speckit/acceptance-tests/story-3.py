"""Exercise the four live discovery layers in the same checkout."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tomllib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import TextContent

from scripts import read_code

ROOT = Path(__file__).resolve().parents[4]
SOURCE = '''\
def old_target() -> str:
    return 'old'


def new_target() -> str:
    return 'new'


def controller() -> str:
    """Run the freshness acceptance controller dispatch."""
    return old_target()


assignment: int = "type mismatch"
'''


@asynccontextmanager
async def _session(server: StdioServerParameters) -> AsyncIterator[ClientSession]:
    """Start and initialize one real MCP stdio connection."""
    async with asyncio.timeout(40), stdio_client(server) as (reader, writer), ClientSession(reader, writer) as client:
        await client.initialize()
        yield client


async def _call(client: ClientSession, name: str, **arguments: str | int) -> str:
    """Return response text after checking the MCP tool result."""
    result = await client.call_tool(name, arguments)
    response = "\n".join(item.text for item in result.content if isinstance(item, TextContent))
    assert not result.isError and response, response
    return response


async def _exercise_mcp(
    project: Path, source: Path, config: dict, capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify semantic, structural, and diagnostic answers from the actual servers."""
    graph = config["codegraph"]
    binary = ROOT / "node_modules/.bin/codegraph"
    assert binary.is_file(), "Run npm ci before story 3 acceptance."
    assert Path(graph["command"]).name == binary.name
    assert graph["args"] == ["serve", "--mcp", "--no-telemetry", "--path", "."]
    graph_env = dict(os.environ)
    graph_env.pop("CODEGRAPH_NO_DAEMON", None)
    graph_env.update(graph["env"], CODEGRAPH_DAEMON_IDLE_TIMEOUT_MS="750")
    subprocess.run(
        [str(binary), "init", "--yes", "--local-only", "."],
        cwd=project, env=graph_env, capture_output=True, text=True, check=True, timeout=40,
    )
    graph_server = StdioServerParameters(
        command=str(binary), args=graph["args"], cwd=project, env=graph_env,
    )
    daemon_pid = project / ".codegraph/daemon.pid"
    async with _session(graph_server) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
        assert tools == {
            f"codegraph_{name}" for name in graph["env"]["CODEGRAPH_MCP_TOOLS"].split(",")
        }
        assert "v1.6.6" in await _call(client, "codegraph_status")
        old = await _call(client, "codegraph_callees", symbol="controller")
        assert "old_target" in old and "new_target" not in old, old
        assert daemon_pid.is_file(), "Production MCP connection did not start the checkout daemon."

    async with asyncio.timeout(8):
        while daemon_pid.exists():
            await asyncio.sleep(0.1)

    source.write_text(SOURCE.replace("return old_target()", "return new_target()"), encoding="utf-8")
    assert read_code.main(["window", "app.py", "8", "11"]) == 0
    assert "return new_target()" in capsys.readouterr().out
    assert not daemon_pid.exists()

    async with _session(graph_server) as client:
        first = await _call(client, "codegraph_callees", symbol="controller")
        assert "new_target" in first and "old_target" not in first, first
        removed = await _call(client, "codegraph_callers", symbol="old_target")
        assert "controller" not in removed, removed

    venv_bin = Path(sys.executable).parent
    semble_server = StdioServerParameters(
        command=str(venv_bin / "semble"), args=config["semble"]["args"], cwd=project,
        env={**os.environ, "SEMBLE_CACHE_LOCATION": str(project.parent / "semble-cache")},
    )
    async with _session(semble_server) as client:
        assert {"search", "find_related"} <= {tool.name for tool in (await client.list_tools()).tools}
        match = await _call(
            client, "search", query="freshness acceptance controller dispatch",
            repo=str(project), top_k=3, max_snippet_lines=10,
        )
        assert "app.py" in match and "controller" in match, match

    lsp_server = StdioServerParameters(
        command=sys.executable, args=config["codebase-lsp"]["args"][2:], cwd=project,
        env={
            **os.environ,
            "PATH": os.pathsep.join((str(venv_bin), os.environ.get("PATH", ""))),
            "PYTHONPATH": str(ROOT),
        },
    )
    async with _session(lsp_server) as client:
        assert {tool.name for tool in (await client.list_tools()).tools} == {"get_type", "get_diagnostics"}
        diagnostic = await _call(client, "get_diagnostics", file_path="app.py")
        assert "app.py" in diagnostic and "reportAssignmentType" in diagnostic, diagnostic


def test_production_discovery_in_one_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """Run all four discovery routes, including a direct read with no graph index."""
    project = tmp_path / "project"
    project.mkdir()
    subprocess.run(["git", "init", "-q", str(project)], check=True, timeout=10)
    source = project / "app.py"
    source.write_text(SOURCE, encoding="utf-8")
    monkeypatch.setattr(read_code, "REPO_ROOT", project)
    assert read_code.main(["window", "app.py", "8", "11"]) == 0
    assert "return old_target()" in capsys.readouterr().out
    assert not (project / ".codegraph").exists()

    with (ROOT / ".codex/config.toml").open("rb") as config_file:
        config = tomllib.load(config_file)["mcp_servers"]
    asyncio.run(_exercise_mcp(project, source, config, capsys))
