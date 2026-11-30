"""Check dependency ownership after removal of the repository-owned graph."""

import tomllib
from pathlib import Path


def test_python_lock_keeps_discovery_dependencies_without_cgc() -> None:
    """Keep Semble, MCP, and Pyright while removing the old graph backend."""
    checkout = Path(__file__).resolve().parents[2]
    with (checkout / "uv.lock").open("rb") as lock:
        names = {package["name"] for package in tomllib.load(lock)["package"]}
    assert {"mcp", "semble", "pyright"} <= names
    assert names.isdisjoint({"codegraphcontext", "kuzu"})
