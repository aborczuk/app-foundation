"""Exercise the Foundation runtime before a benchmark makes model requests."""

import asyncio
import json
import os
import re
import shlex
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from typing import Any
from unittest.mock import patch


def _run(args: list[str], *, input_text: str | None = None, env: dict[str, str] | None = None) -> str:
    """Run a local check and keep subprocess errors short."""
    result = subprocess.run(args, input=input_text, env=env, capture_output=True, text=True, timeout=30)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise RuntimeError(f"{Path(args[0]).name} exited {result.returncode}: {' '.join(detail[:3])[:400]}")
    return result.stdout + result.stderr


def _redirect(hook: list[str], command: list[str], target: Path) -> list[str]:
    """Extract the actual replacement from a shell tool denial."""
    payload = {"cwd": str(target), "tool_name": "Bash", "tool_input": {
        "command": shlex.join(command), "workdir": str(target),
    }}
    output = _run(hook, input_text=json.dumps(payload))
    for line in output.splitlines():
        decision = json.loads(line).get("hookSpecificOutput", {})
        if decision.get("permissionDecision") == "deny":
            match = re.search(r"`([^`]+)`", decision.get("permissionDecisionReason", ""))
            if match:
                return shlex.split(match[1])
    raise RuntimeError(f"{Path(hook[-1]).name} returned no runnable replacement for {command[0]}")


def _diff(hook: list[str], target: Path) -> None:
    """Verify a bounded patch in the actual target using a disposable index."""
    with TemporaryDirectory() as workspace, TemporaryDirectory(dir=target, prefix=".benchmark-preflight-") as scratch:
        fixture = Path(scratch) / "diff.txt"
        fixture.write_text("foundation-diff-probe\n" * 220, encoding="utf-8")
        env = os.environ | {"GIT_INDEX_FILE": str(Path(workspace) / "index")}
        relative = str(fixture.relative_to(target))
        _run(["git", "add", "-f", "-N", "--", relative], env=env)
        replacement = _redirect(hook, ["git", "diff", "--", relative], target)
        output = _run(replacement, env=env)
        if "+foundation-diff-probe" not in output or "truncated by git_diff_guard" not in output:
            raise RuntimeError("replacement did not return the bounded target patch")


def _pytest(hook: list[str], target: Path, python: Path) -> None:
    """Confirm the replacement collects a fixture through the target interpreter."""
    with TemporaryDirectory(dir=target, prefix=".benchmark-preflight-") as scratch:
        fixture = Path(scratch) / "test_foundation_preflight.py"
        fixture.write_text(
            f"import sys\nfrom pathlib import Path\nassert Path(sys.executable) == Path({str(python)!r})\n"
            "def test_foundation_preflight():\n    pass\n", encoding="utf-8",
        )
        replacement = _redirect(hook, ["pytest", "--collect-only", "--noconftest", "-p", "no:cacheprovider", str(fixture)], target)
        output = _run(replacement)
        log_path = next((line.removeprefix("log_file: ") for line in output.splitlines() if line.startswith("log_file: ")), None)
        if log_path is None:
            raise RuntimeError("replacement did not produce a pytest collection log")
        log = Path(log_path)
        try:
            if "::test_foundation_preflight" not in log.read_text() and "1 test collected" not in output:
                raise RuntimeError("replacement did not collect the fixture through the target Python")
        finally:
            log.unlink(missing_ok=True)


async def _semble(server: dict[str, Any], target: Path) -> None:
    """Start the configured MCP command cold and verify its existing index stays intact."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import get_default_environment, stdio_client
    from semble.cache import get_validated_cache
    from semble.index.types import PersistencePath
    from semble.types import ContentType

    inherited = {name: os.environ[name] for name in server.get("env_vars", []) if name in os.environ}
    env = inherited | server.get("env", {}) | {"HF_HUB_OFFLINE": "1"}
    args = list(server.get("args", []))
    selection = args[args.index("--content") + 1] if "--content" in args else "code"
    content = list(ContentType) if selection == "all" else [ContentType(selection)]
    with patch.dict(os.environ, get_default_environment() | env, clear=True):
        cache = get_validated_cache(str(target), None, content)
    if cache is None:
        raise RuntimeError("no valid warmed index for the configured stdio environment and task checkout")
    metadata = PersistencePath.from_path(cache).metadata
    before = metadata.stat().st_mtime_ns
    params = StdioServerParameters(command=server["command"], args=args, env=env, cwd=target)
    with TemporaryFile(mode="w+", encoding="utf-8") as stderr:
        async with stdio_client(params, errlog=stderr) as (reader, writer):
            async with ClientSession(reader, writer) as client:
                await client.initialize()
                response = await client.call_tool("search", {"query": "main function", "repo": str(target),
                                                              "top_k": 1, "max_snippet_lines": 0})
                result = response.structuredContent
                if response.isError or not result or not json.loads(result["result"])["results"]:
                    raise RuntimeError("configured Semble search returned no result")
        stderr.seek(0)
        if metadata.stat().st_mtime_ns != before or any("building index from tokens" in line.lower() for line in stderr):
            raise RuntimeError("Semble rebuilt its index during the cold query")


def _codegraph_status_text(response: Any) -> str:
    """Return a healthy CodeGraph status response or explain why its index is missing."""
    if response.isError:
        detail = " ".join(getattr(content, "text", "") for content in response.content)
        raise RuntimeError(f"CodeGraph status MCP call failed: {detail[:300]}")
    text = "\n".join(getattr(content, "text", "") for content in response.content)
    files = re.search(r"Files indexed:\*{0,2}\s*(\d+)", text)
    nodes = re.search(r"Total nodes:\*{0,2}\s*(\d+)", text)
    if files is None or nodes is None:
        raise RuntimeError("CodeGraph status did not report indexed files and nodes")
    if int(files.group(1)) == 0 or int(nodes.group(1)) == 0:
        raise RuntimeError("CodeGraph index is empty; prepare the task image with codegraph init")
    return text


async def _codegraph(server: dict[str, Any], target: Path) -> None:
    """Verify the prebuilt task checkout index through the configured MCP server."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    inherited = {name: os.environ[name] for name in server.get("env_vars", []) if name in os.environ}
    env = inherited | server.get("env", {})
    params = StdioServerParameters(
        command=server["command"], args=list(server.get("args", [])), env=env, cwd=target,
    )
    with TemporaryFile(mode="w+", encoding="utf-8") as stderr:
        try:
            async with stdio_client(params, errlog=stderr) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    status = await client.call_tool("codegraph_status", {"projectPath": str(target)})
                    _codegraph_status_text(status)
                    probe = await client.call_tool("codegraph_search", {
                        "query": "main", "limit": 1, "projectPath": str(target),
                    })
                    if probe.isError:
                        raise RuntimeError("CodeGraph structural search MCP call failed")
        except Exception as error:
            stderr.seek(0)
            excerpt = " | ".join(stderr.read().splitlines()[-4:])[:300]
            if excerpt:
                raise RuntimeError(f"CodeGraph MCP check failed: {error}; stderr: {excerpt}") from error
            raise


def _check(name: str, run: Callable[[], None]) -> None:
    """Emit one small status record without printing the underlying tool transcript."""
    started = time.monotonic()
    try:
        run()
    except Exception as error:
        outcome: dict[str, object] = {"check": name, "status": "failed", "detail": str(error)[:400]}
    else:
        outcome = {"check": name, "status": "passed"}
    outcome["elapsed_seconds"] = round(time.monotonic() - started, 3)
    print(json.dumps(outcome), flush=True)


def main() -> None:
    """Run only the checks applicable to the selected Foundation components."""
    foundation = Path(sys.argv[1]).resolve()
    settings = json.loads(sys.argv[2])
    target = Path.cwd().resolve()
    required_files = ("pyproject.toml", "uv.lock", "uv_env.py", "scripts/hook_pretool_dispatch.py")
    missing = [name for name in required_files if not (foundation / name).is_file()]
    if missing:
        print(json.dumps({
            "check": "Foundation runtime root",
            "status": "failed",
            "detail": f"{foundation} is missing required runtime files: {', '.join(missing)}",
        }), flush=True)
        return
    if server := settings["semble"]:
        _check("Semble cold cached MCP search", lambda: asyncio.run(asyncio.wait_for(_semble(server, target), 35)))
    if server := settings.get("codegraph"):
        _check("CodeGraph cold indexed MCP search", lambda: asyncio.run(asyncio.wait_for(_codegraph(server, target), 35)))
    hooks = [shlex.split(hook["command"]) for group in settings["hooks"] for hook in group["hooks"]]
    dispatch = next((hook for hook in hooks if hook[-1].endswith("/hook_pretool_dispatch.py")), None)
    diff = next((hook for hook in hooks if hook[-1].endswith("/hook_enforce_git_diff_guard.py")), dispatch)
    if diff is not None:
        _check("target git diff redirect", lambda: _diff(diff, target))
    pytest_hook = next((hook for hook in hooks if hook[-1].endswith("/hook_enforce_pytest_guard.py")), None)
    if pytest_hook is None and dispatch is not None and any((target / name).exists() for name in (
        "pyproject.toml", "pytest.ini", "setup.py", "setup.cfg", ".venv/bin/pytest",
    )):
        pytest_hook = [sys.executable, str(foundation / "scripts/hook_enforce_pytest_guard.py")]
    if pytest_hook is not None:
        sys.path.insert(0, str(foundation))
        from uv_env import target_python

        python = (Path(sys.executable) if target == foundation else target_python(target)) or target / ".venv/bin/python"
        _check("target pytest redirect and collection", lambda: _pytest(pytest_hook, target, python))


if __name__ == "__main__":
    main()
