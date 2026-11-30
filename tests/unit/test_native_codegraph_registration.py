"""Check the checked-in Codex launch contract for native CodeGraph."""

import json
import tomllib
from pathlib import Path


def test_codex_launches_pinned_native_codegraph_for_the_checkout() -> None:
    """Require the native binary, checkout path, tool set, and telemetry opt-out."""
    config_path = Path(__file__).resolve().parents[2] / ".codex/config.toml"
    with config_path.open("rb") as config:
        registration = tomllib.load(config)["mcp_servers"]["codegraph"]

    checkout = Path(registration["cwd"])
    assert checkout.is_absolute()
    assert Path(registration["command"]) == checkout / "node_modules/.bin/codegraph"
    assert registration["args"] == ["serve", "--mcp", "--no-telemetry", "--path", "."]
    assert set(registration["env"]["CODEGRAPH_MCP_TOOLS"].split(",")) == {
        "explore", "search", "callers", "callees", "impact", "status"
    }


def test_claude_uses_the_same_native_codegraph_launch() -> None:
    """Match Claude's graph backend and tools to the Codex registration."""
    checkout = Path(__file__).resolve().parents[2]
    with (checkout / ".codex/config.toml").open("rb") as config:
        codex = tomllib.load(config)["mcp_servers"]["codegraph"]
    settings = json.loads((checkout / ".claude/settings.json").read_text())
    claude = settings["mcpServers"]["codegraph"]
    for key in ("command", "args", "cwd"):
        assert claude[key] == codex[key]
    assert claude["env"]["CODEGRAPH_MCP_TOOLS"] == codex["env"]["CODEGRAPH_MCP_TOOLS"]
